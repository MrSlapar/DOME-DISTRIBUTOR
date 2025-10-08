"""Alastria JSON-RPC adapter implementation."""

import json
import asyncio
import aiohttp
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from urllib.parse import urljoin

from .base import BaseNetworkAdapter, NetworkConfig, ConnectionError, PublicationError
from dome_ied.models.event import Event
from dome_ied.models.network import NetworkPublicationResult
from dome_ied.utils.logging import get_network_logger

logger = get_network_logger()


class AlastriaAdapter(BaseNetworkAdapter):
    """Alastria JSON-RPC adapter for enterprise blockchain integration."""
    
    def __init__(self, config: NetworkConfig):
        super().__init__(config)
        self.http_session: Optional[aiohttp.ClientSession] = None
        self.rpc_id_counter = 0
        self.subscription_callbacks: Dict[str, Callable] = {}
        self._polling_task: Optional[asyncio.Task] = None
        self._polling_interval = 5.0  # Poll every 5 seconds for new events
    
    async def connect(self) -> None:
        """Establish HTTP session for JSON-RPC calls."""
        try:
            async with self._connection_lock:
                if self.is_connected:
                    return
                
                logger.info("Connecting to Alastria", endpoint=self.config.endpoint)
                
                # Create HTTP session with connection pooling
                connector = aiohttp.TCPConnector(
                    limit=self.config.max_connections,
                    limit_per_host=self.config.max_connections,
                    ttl_dns_cache=300,
                    use_dns_cache=True,
                    keepalive_timeout=30,
                    enable_cleanup_closed=True
                )
                
                timeout = aiohttp.ClientTimeout(total=self.config.timeout)
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.config.api_key}",
                    "User-Agent": "DOME-IED/1.0",
                    "X-Client-Version": "1.0.0"
                }
                
                self.http_session = aiohttp.ClientSession(
                    connector=connector,
                    timeout=timeout,
                    headers=headers,
                    raise_for_status=True
                )
                
                # Test connection with a simple health check
                await self._test_connection()
                
                self.is_connected = True
                self._update_stats("connect", success=True)
                
                # Start event polling for subscriptions
                if self.subscription_callbacks:
                    self._polling_task = asyncio.create_task(self._event_polling_loop())
                
                logger.info(
                    "Successfully connected to Alastria",
                    endpoint=self.config.endpoint,
                    max_connections=self.config.max_connections
                )
                
        except Exception as e:
            self._update_stats("connect", success=False)
            logger.error("Failed to connect to Alastria", error=str(e))
            raise ConnectionError(f"Alastria connection failed: {e}")
    
    async def disconnect(self) -> None:
        """Close HTTP session."""
        try:
            async with self._connection_lock:
                if not self.is_connected:
                    return
                
                # Cancel polling task
                if self._polling_task:
                    self._polling_task.cancel()
                    try:
                        await self._polling_task
                    except asyncio.CancelledError:
                        pass
                
                # Close HTTP session
                if self.http_session:
                    await self.http_session.close()
                    self.http_session = None
                
                self.is_connected = False
                logger.info("Disconnected from Alastria")
                
        except Exception as e:
            logger.error("Error during Alastria disconnect", error=str(e))
    
    async def _create_connection(self) -> aiohttp.ClientSession:
        """Return the shared HTTP session."""
        if not self.http_session:
            raise ConnectionError("HTTP session not initialized")
        return self.http_session
    
    async def _close_connection(self, connection: aiohttp.ClientSession) -> None:
        """HTTP session is shared, so no individual connection closing."""
        pass
    
    async def _test_connection(self) -> None:
        """Test connection to Alastria network."""
        try:
            # Call eth_blockNumber to test connectivity
            response = await self._make_rpc_call("eth_blockNumber", [])
            
            if "result" not in response:
                raise ConnectionError("Invalid response from Alastria")
            
            block_number = int(response["result"], 16)
            logger.debug("Alastria connection test successful", block_number=block_number)
            
        except Exception as e:
            raise ConnectionError(f"Alastria connection test failed: {e}")
    
    async def _make_rpc_call(self, method: str, params: List[Any]) -> Dict[str, Any]:
        """Make JSON-RPC call to Alastria."""
        if not self.http_session:
            raise ConnectionError("Not connected to Alastria")
        
        self.rpc_id_counter += 1
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
            "id": self.rpc_id_counter
        }
        
        try:
            async with self.http_session.post(self.config.endpoint, json=payload) as response:
                data = await response.json()
                
                if "error" in data:
                    raise PublicationError(f"RPC error: {data['error']}")
                
                return data
                
        except aiohttp.ClientError as e:
            raise ConnectionError(f"HTTP error: {e}")
    
    async def publish_event(self, event: Event) -> NetworkPublicationResult:
        """Publish event to Alastria via JSON-RPC."""
        start_time = datetime.utcnow()
        
        try:
            # Rate limiting
            async with self.rate_limiter:
                # Prepare event data for Alastria smart contract
                event_data = {
                    "globalId": event.global_id,
                    "eventType": event.event_type.value,
                    "payload": json.dumps(event.payload),
                    "metadata": {
                        "source": event.metadata.source,
                        "timestamp": int(event.metadata.timestamp.timestamp()),
                        "version": event.metadata.version,
                        "correlationId": event.metadata.correlation_id or ""
                    },
                    "env": event.env,
                    "publishedAt": int(start_time.timestamp()),
                    "network": "alastria"
                }
                
                # Convert to hex-encoded parameters for smart contract call
                event_json = json.dumps(event_data)
                event_hex = "0x" + event_json.encode('utf-8').hex()
                
                # Call smart contract method to publish event
                # Assuming there's a publishEvent method in the DOME smart contract
                params = [
                    {
                        "to": self._get_dome_contract_address(),
                        "data": self._encode_function_call("publishEvent", [event_hex]),
                        "gas": "0x5208",  # 21000 gas
                        "gasPrice": "0x9184e72a000",  # 10 gwei
                        "from": self._get_publisher_address()
                    },
                    "latest"
                ]
                
                response = await self._make_rpc_call("eth_call", params)
                
                # For actual transaction, we would use eth_sendTransaction
                # For now, simulate successful publication
                if response.get("result"):
                    # Simulate sending transaction
                    tx_params = params[0].copy()
                    tx_response = await self._make_rpc_call("eth_sendTransaction", [tx_params])
                    
                    transaction_hash = tx_response.get("result")
                    
                    if transaction_hash:
                        # Wait for transaction receipt
                        receipt = await self._wait_for_transaction_receipt(transaction_hash)
                        
                        end_time = datetime.utcnow()
                        latency = (end_time - start_time).total_seconds() * 1000
                        
                        self._update_stats("publish_event", success=True)
                        
                        return NetworkPublicationResult(
                            network="alastria",
                            success=True,
                            transaction_hash=transaction_hash,
                            block_number=int(receipt.get("blockNumber", "0x0"), 16),
                            timestamp=end_time,
                            latency=latency,
                            gas_used=int(receipt.get("gasUsed", "0x0"), 16),
                            error=None
                        )
                    else:
                        raise PublicationError("No transaction hash returned")
                else:
                    raise PublicationError("Smart contract call failed")
                    
        except Exception as e:
            self._update_stats("publish_event", success=False)
            end_time = datetime.utcnow()
            latency = (end_time - start_time).total_seconds() * 1000
            
            logger.error(
                "Failed to publish event to Alastria",
                global_id=event.global_id,
                error=str(e),
                latency=latency
            )
            
            return NetworkPublicationResult(
                network="alastria",
                success=False,
                transaction_hash=None,
                block_number=None,
                timestamp=end_time,
                latency=latency,
                gas_used=None,
                error=str(e)
            )
    
    async def _wait_for_transaction_receipt(self, tx_hash: str, max_wait: int = 60) -> Dict[str, Any]:
        """Wait for transaction receipt."""
        for _ in range(max_wait):
            try:
                response = await self._make_rpc_call("eth_getTransactionReceipt", [tx_hash])
                receipt = response.get("result")
                
                if receipt:
                    return receipt
                
                await asyncio.sleep(1)
                
            except Exception as e:
                logger.warning("Error getting transaction receipt", tx_hash=tx_hash, error=str(e))
                await asyncio.sleep(1)
        
        raise PublicationError(f"Transaction receipt timeout for {tx_hash}")
    
    def _get_dome_contract_address(self) -> str:
        """Get DOME smart contract address on Alastria."""
        # This would be configured based on the actual deployment
        return "0x742d35Cc6639C0532fbe9002d95A4e3C3F829e36"  # Placeholder
    
    def _get_publisher_address(self) -> str:
        """Get publisher address for transactions."""
        # This would be derived from the API key or configured
        return "0x8ba1f109551bD432803012645Hac136c39d2172"  # Placeholder
    
    def _encode_function_call(self, function_name: str, params: List[Any]) -> str:
        """Encode smart contract function call."""
        # This is a simplified implementation
        # In practice, you'd use web3.py or similar for proper ABI encoding
        function_selector = "0x" + function_name[:8].ljust(8, '0').encode().hex()
        
        # Simplified parameter encoding - in practice use proper ABI encoding
        encoded_params = ""
        for param in params:
            if isinstance(param, str) and param.startswith("0x"):
                encoded_params += param[2:].ljust(64, '0')
        
        return function_selector + encoded_params
    
    async def subscribe_to_events(self, 
                                  callback: Callable[[Event], None],
                                  filters: Optional[Dict[str, Any]] = None) -> str:
        """Subscribe to events from Alastria (via polling)."""
        subscription_id = f"alastria_sub_{len(self.subscription_callbacks)}"
        
        try:
            # Store callback for polling
            self.subscription_callbacks[subscription_id] = {
                "callback": callback,
                "filters": filters or {},
                "last_block": await self._get_latest_block_number()
            }
            
            # Start polling if not already running
            if not self._polling_task and self.is_connected:
                self._polling_task = asyncio.create_task(self._event_polling_loop())
            
            logger.info(
                "Subscribed to Alastria events",
                subscription_id=subscription_id,
                filters=filters
            )
            
            return subscription_id
            
        except Exception as e:
            logger.error("Failed to subscribe to Alastria events", error=str(e))
            raise
    
    async def unsubscribe_from_events(self, subscription_id: str) -> None:
        """Unsubscribe from Alastria events."""
        if subscription_id in self.subscription_callbacks:
            del self.subscription_callbacks[subscription_id]
            
            # Stop polling if no more subscriptions
            if not self.subscription_callbacks and self._polling_task:
                self._polling_task.cancel()
                self._polling_task = None
            
            logger.info("Unsubscribed from Alastria events", subscription_id=subscription_id)
    
    async def _get_latest_block_number(self) -> int:
        """Get latest block number."""
        response = await self._make_rpc_call("eth_blockNumber", [])
        return int(response["result"], 16)
    
    async def _event_polling_loop(self) -> None:
        """Poll for new events from Alastria."""
        while self.is_connected and self.subscription_callbacks:
            try:
                current_block = await self._get_latest_block_number()
                
                for subscription_id, sub_data in self.subscription_callbacks.items():
                    try:
                        last_block = sub_data["last_block"]
                        
                        if current_block > last_block:
                            # Get events from new blocks
                            events = await self._get_events_in_range(
                                last_block + 1,
                                current_block,
                                sub_data["filters"]
                            )
                            
                            # Process events
                            for event in events:
                                await sub_data["callback"](event)
                            
                            # Update last processed block
                            sub_data["last_block"] = current_block
                    
                    except Exception as e:
                        logger.error(
                            "Error processing events for subscription",
                            subscription_id=subscription_id,
                            error=str(e)
                        )
                
                await asyncio.sleep(self._polling_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in event polling loop", error=str(e))
                await asyncio.sleep(self._polling_interval)
    
    async def _get_events_in_range(self, from_block: int, to_block: int, 
                                   filters: Dict[str, Any]) -> List[Event]:
        """Get events from block range."""
        events = []
        
        try:
            # Get logs from the DOME contract
            params = [{
                "fromBlock": hex(from_block),
                "toBlock": hex(to_block),
                "address": self._get_dome_contract_address(),
                "topics": self._build_topics_filter(filters)
            }]
            
            response = await self._make_rpc_call("eth_getLogs", params)
            logs = response.get("result", [])
            
            for log in logs:
                try:
                    event = await self._parse_log_to_event(log)
                    if event:
                        events.append(event)
                except Exception as e:
                    logger.warning("Failed to parse log", log=log, error=str(e))
            
        except Exception as e:
            logger.error("Failed to get events", error=str(e))
        
        return events
    
    def _build_topics_filter(self, filters: Dict[str, Any]) -> List[str]:
        """Build topics filter for event logs."""
        # This would build proper topic filters based on the smart contract ABI
        # For now, return empty list to get all events
        return []
    
    async def _parse_log_to_event(self, log: Dict[str, Any]) -> Optional[Event]:
        """Parse Ethereum log to Event object."""
        try:
            # This would properly decode the log data using ABI
            # For now, create a placeholder event
            return Event(
                global_id=f"alastria_{log.get('transactionHash', '')}",
                event_type="dome_event",
                payload={"log_data": log.get("data", "")},
                metadata={
                    "source": "alastria",
                    "timestamp": datetime.utcnow(),
                    "version": "1.0",
                    "correlation_id": log.get("transactionHash")
                },
                env="production"
            )
        except Exception as e:
            logger.error("Failed to parse log to event", error=str(e))
            return None
    
    async def health_check(self) -> bool:
        """Check Alastria connection health."""
        try:
            if not self.is_connected or not self.http_session:
                return False
            
            # Simple health check - get latest block number
            response = await self._make_rpc_call("eth_blockNumber", [])
            return "result" in response
            
        except Exception as e:
            logger.warning("Alastria health check failed", error=str(e))
            return False