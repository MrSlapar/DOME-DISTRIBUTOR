"""
Tolar HashNET Node Wallet - gRPC klient za lokalni Tolar node
Omogoča pravo ustvarjanje walletov in podpisovanje transakcij.
"""

import asyncio
import subprocess
import json
import tempfile
import os
from typing import Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass

from dome_ied.utils.logging import get_network_logger

logger = get_network_logger()


@dataclass
class TolarNodeAccount:
    """Tolar account created via node gRPC."""
    address: str
    name: str
    created_at: str
    keystore_info: Dict[str, Any]


class TolarNodeWallet:
    """Tolar wallet using local node via gRPC calls."""
    
    def __init__(self, node_endpoint: str = "127.0.0.1:9200", proto_dir: str = None):
        self.node_endpoint = node_endpoint
        self.proto_dir = proto_dir or os.path.expanduser("~/tolar_node/proto")
        self.accounts: List[TolarNodeAccount] = []
        self.master_password = "DomeIED_Tolar_TestKey_2025!"
        
    async def check_node_connection(self) -> bool:
        """Check if Tolar node is running and accessible."""
        try:
            result = await self._grpc_call(
                "blockchain.proto",
                "tolar.proto.BlockchainService/GetLatestBlock",
                {}
            )
            
            if result and "block_index" in result:
                logger.info("Tolar node connection verified", block=result.get("block_index"))
                return True
            else:
                logger.error("Invalid response from Tolar node", result=result)
                return False
                
        except Exception as e:
            logger.error("Failed to connect to Tolar node", error=str(e))
            return False
    
    async def initialize_keystore(self) -> bool:
        """Initialize keystore with master password."""
        try:
            logger.info("Initializing Tolar keystore")
            
            result = await self._grpc_call(
                "account.proto",
                "tolar.proto.AccountService/Create",
                {"master_password": self.master_password}
            )
            
            if result:
                logger.info("Keystore initialized successfully")
                return True
            else:
                logger.warning("Keystore may already exist or initialization failed")
                return True  # Continue anyway
                
        except Exception as e:
            logger.error("Failed to initialize keystore", error=str(e))
            return False
    
    async def create_new_address(self, name: str = None) -> TolarNodeAccount:
        """Create new Tolar address via node gRPC."""
        account_name = name or f"DomeIED_Account_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        try:
            logger.info("Creating new Tolar address", name=account_name)
            
            # First ensure keystore is initialized
            await self.initialize_keystore()
            
            # Create new address
            result = await self._grpc_call(
                "account.proto",
                "tolar.proto.AccountService/CreateNewAddress",
                {
                    "name": account_name,
                    "lock_password": "DomeTestPassword",
                    "lock_hint": "DOME IED Test Account"
                }
            )
            
            if result and "address" in result:
                account = TolarNodeAccount(
                    address=result["address"],
                    name=account_name,
                    created_at=datetime.now().isoformat(),
                    keystore_info=result
                )
                
                self.accounts.append(account)
                logger.info("Tolar address created successfully", 
                          address=account.address, name=account_name)
                return account
            else:
                raise Exception(f"Invalid response from node: {result}")
                
        except Exception as e:
            logger.error("Failed to create Tolar address", error=str(e))
            raise
    
    async def list_addresses(self) -> List[Dict[str, Any]]:
        """List all addresses in keystore."""
        try:
            result = await self._grpc_call(
                "account.proto", 
                "tolar.proto.AccountService/ListAddresses",
                {}
            )
            
            if result and "addresses" in result:
                return result["addresses"]
            else:
                return []
                
        except Exception as e:
            logger.error("Failed to list addresses", error=str(e))
            return []
    
    async def get_balance(self, address: str) -> int:
        """Get balance for address via node."""
        try:
            result = await self._grpc_call(
                "blockchain.proto",
                "tolar.proto.BlockchainService/GetBalance",
                {"address": address}
            )
            
            if result and "balance" in result:
                return int(result["balance"])
            else:
                return 0
                
        except Exception as e:
            logger.error("Failed to get balance", address=address, error=str(e))
            return 0
    
    async def send_transaction(self, from_address: str, to_address: str, 
                             amount: int, data: str = None) -> str:
        """Send transaction via node."""
        try:
            logger.info("Sending transaction via node", 
                       from_addr=from_address, to_addr=to_address, amount=amount)
            
            tx_data = {
                "sender_address": from_address,
                "receiver_address": to_address, 
                "amount": str(amount),
                "gas": "21000",
                "gas_price": "1000000000000",
                "data": data or ""
            }
            
            result = await self._grpc_call(
                "transaction.proto",
                "tolar.proto.TransactionService/SendTransaction",
                tx_data
            )
            
            if result and "transaction_hash" in result:
                logger.info("Transaction sent successfully", tx_hash=result["transaction_hash"])
                return result["transaction_hash"]
            else:
                raise Exception(f"Transaction failed: {result}")
                
        except Exception as e:
            logger.error("Failed to send transaction", error=str(e))
            raise
    
    async def _grpc_call(self, proto_file: str, service_method: str, 
                        data: Dict[str, Any]) -> Dict[str, Any]:
        """Make gRPC call to Tolar node using grpcurl."""
        
        # Create temporary file for input data
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(data, f)
            temp_file = f.name
        
        try:
            # Build grpcurl command
            cmd = [
                "grpcurl",
                "-d", "@",
                "-plaintext",
                "-import-path", self.proto_dir,
                "-proto", proto_file,
                self.node_endpoint,
                service_method
            ]
            
            # Execute grpcurl
            with open(temp_file, 'r') as input_file:
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdin=input_file,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                
                stdout, stderr = await process.communicate()
            
            if process.returncode != 0:
                error_msg = stderr.decode().strip()
                raise Exception(f"grpcurl failed: {error_msg}")
            
            # Parse response
            response_text = stdout.decode().strip()
            if not response_text:
                return {}
                
            try:
                return json.loads(response_text)
            except json.JSONDecodeError:
                logger.warning("Non-JSON response from grpcurl", response=response_text)
                return {"raw_response": response_text}
                
        finally:
            # Cleanup temp file
            try:
                os.unlink(temp_file)
            except:
                pass
    
    async def get_node_status(self) -> Dict[str, Any]:
        """Get comprehensive node status."""
        try:
            # Get latest block
            block_info = await self._grpc_call(
                "blockchain.proto",
                "tolar.proto.BlockchainService/GetLatestBlock", 
                {}
            )
            
            # List addresses
            addresses = await self.list_addresses()
            
            return {
                "node_connected": True,
                "latest_block": block_info.get("block_index", 0),
                "addresses_count": len(addresses),
                "addresses": addresses,
                "proto_dir": self.proto_dir,
                "endpoint": self.node_endpoint
            }
            
        except Exception as e:
            return {
                "node_connected": False,
                "error": str(e),
                "proto_dir": self.proto_dir,
                "endpoint": self.node_endpoint
            }


# Helper functions
async def create_demo_node_wallet(node_endpoint: str = "127.0.0.1:9200") -> TolarNodeWallet:
    """Create demo wallet connected to local Tolar node."""
    wallet = TolarNodeWallet(node_endpoint)
    
    # Test connection
    if not await wallet.check_node_connection():
        raise Exception("Cannot connect to Tolar node. Is it running?")
    
    logger.info("Demo node wallet created successfully")
    return wallet


def format_tolar_amount(atomic_units: int) -> str:
    """Format atomic units to human readable TOL amount."""
    tol_amount = atomic_units / (10 ** 18)
    return f"{tol_amount:.6f} TOL"