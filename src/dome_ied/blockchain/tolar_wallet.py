"""Tolar HashNET wallet management and transaction signing."""

import asyncio
import json
import secrets
from typing import Dict, Any, Optional, Tuple
from datetime import datetime
import aiohttp

from dome_ied.utils.logging import get_network_logger

logger = get_network_logger()


class TolarWallet:
    """Tolar HashNET wallet management for transaction signing."""
    
    def __init__(self, endpoint: str):
        self.endpoint = endpoint
        self.session: Optional[aiohttp.ClientSession] = None
        self.rpc_id_counter = 0
        
        # Wallet state
        self.master_password = None
        self.addresses = {}
        self.is_initialized = False
    
    async def initialize_session(self):
        """Initialize HTTP session for JSON-RPC calls."""
        if not self.session:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30),
                headers={"Content-Type": "application/json"}
            )
    
    async def close(self):
        """Close HTTP session."""
        if self.session:
            await self.session.close()
    
    async def _make_rpc_call(self, method: str, params: list) -> Dict[str, Any]:
        """Make JSON-RPC call to Tolar endpoint."""
        await self.initialize_session()
        
        self.rpc_id_counter += 1
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
            "id": self.rpc_id_counter
        }
        
        try:
            async with self.session.post(self.endpoint, json=payload) as response:
                if response.status != 200:
                    raise Exception(f"HTTP {response.status}: {await response.text()}")
                
                result = await response.json()
                
                if "error" in result:
                    error = result["error"]
                    raise Exception(f"RPC Error {error.get('code', 'unknown')}: {error.get('message', 'Unknown error')}")
                
                return result
        except aiohttp.ClientError as e:
            raise Exception(f"HTTP request failed: {e}")
    
    async def create_account(self, master_password: str, mnemonic: Optional[str] = None) -> Dict[str, Any]:
        """Create new Tolar account."""
        logger.info("Creating new Tolar account")
        
        params = [master_password]
        if mnemonic:
            params.append(mnemonic)
        
        try:
            result = await self._make_rpc_call("account_create", params)
            
            if result.get("result"):
                self.master_password = master_password
                logger.info("Account created successfully")
                return result["result"]
            else:
                raise Exception("Account creation failed - no result returned")
                
        except Exception as e:
            logger.error(f"Failed to create account: {e}")
            raise
    
    async def open_account(self, master_password: str) -> bool:
        """Open existing account with master password."""
        logger.info("Opening existing Tolar account")
        
        try:
            result = await self._make_rpc_call("account_open", [master_password])
            
            if result.get("result") is True:
                self.master_password = master_password
                self.is_initialized = True
                logger.info("Account opened successfully")
                return True
            else:
                logger.error("Failed to open account")
                return False
                
        except Exception as e:
            logger.error(f"Failed to open account: {e}")
            return False
    
    async def create_new_address(self, name: str, lock_password: str, lock_hint: str = "") -> str:
        """Create new address in the account."""
        if not self.is_initialized:
            raise Exception("Account not initialized. Call open_account first.")
        
        logger.info(f"Creating new address: {name}")
        
        try:
            result = await self._make_rpc_call(
                "account_createNewAddress", 
                [name, lock_password, lock_hint]
            )
            
            address = result.get("result")
            if address:
                self.addresses[name] = {
                    "address": address,
                    "lock_password": lock_password,
                    "lock_hint": lock_hint,
                    "created_at": datetime.now().isoformat()
                }
                logger.info(f"Created address: {address}")
                return address
            else:
                raise Exception("Address creation failed")
                
        except Exception as e:
            logger.error(f"Failed to create address: {e}")
            raise
    
    async def list_addresses(self) -> list:
        """List all addresses in the account."""
        if not self.is_initialized:
            raise Exception("Account not initialized")
        
        try:
            result = await self._make_rpc_call("account_listAddresses", [])
            addresses = result.get("result", [])
            logger.info(f"Found {len(addresses)} addresses")
            return addresses
            
        except Exception as e:
            logger.error(f"Failed to list addresses: {e}")
            return []
    
    async def get_balance(self, address: str) -> int:
        """Get balance for address in atomic units."""
        try:
            result = await self._make_rpc_call("tol_getLatestBalance", [address])
            balance = result.get("result", 0)
            logger.debug(f"Balance for {address}: {balance}")
            return int(balance)
            
        except Exception as e:
            logger.error(f"Failed to get balance for {address}: {e}")
            return 0
    
    async def get_nonce(self, address: str) -> int:
        """Get next nonce for address."""
        try:
            result = await self._make_rpc_call("tol_getNonce", [address])
            nonce = result.get("result", 0)
            logger.debug(f"Nonce for {address}: {nonce}")
            return int(nonce)
            
        except Exception as e:
            logger.error(f"Failed to get nonce for {address}: {e}")
            return 0
    
    async def estimate_gas(self, sender_address: str, receiver_address: str, 
                          amount: int, data: str = "0x") -> int:
        """Estimate gas for transaction."""
        try:
            result = await self._make_rpc_call("tol_getGasEstimate", [
                sender_address,
                receiver_address, 
                str(amount),
                "1000000",  # max_gas
                "1",        # gas_price
                data,
                None,       # nonce - let it auto-calculate
                "1"         # network_id
            ])
            
            gas = result.get("result", 21000)
            logger.debug(f"Gas estimate: {gas}")
            return int(gas)
            
        except Exception as e:
            logger.warning(f"Gas estimation failed: {e}, using default 21000")
            return 21000
    
    async def send_transaction(self, sender_address: str, receiver_address: str,
                              amount: int, sender_password: str, 
                              data: str = "0x") -> str:
        """Send transaction and return transaction hash."""
        if not self.is_initialized:
            raise Exception("Account not initialized")
        
        logger.info(f"Sending transaction: {amount} from {sender_address} to {receiver_address}")
        
        try:
            # Get nonce
            nonce = await self.get_nonce(sender_address)
            
            # Estimate gas
            gas = await self.estimate_gas(sender_address, receiver_address, amount, data)
            
            # Send transaction
            result = await self._make_rpc_call("account_sendRawTransaction", [
                sender_address,
                receiver_address,
                str(amount),
                sender_password,
                str(gas),
                "1",        # gas_price (1 atomic unit)
                data,
                str(nonce),
                "1"         # network_id (testnet)
            ])
            
            tx_hash = result.get("result")
            if tx_hash:
                logger.info(f"Transaction sent: {tx_hash}")
                return tx_hash
            else:
                raise Exception("Transaction failed - no hash returned")
                
        except Exception as e:
            logger.error(f"Failed to send transaction: {e}")
            raise
    
    async def get_transaction_status(self, tx_hash: str) -> Dict[str, Any]:
        """Get transaction details and status."""
        try:
            # Get transaction details
            tx_result = await self._make_rpc_call("tol_getTransaction", [tx_hash])
            transaction = tx_result.get("result")
            
            # Get transaction receipt
            receipt_result = await self._make_rpc_call("tol_getTransactionReceipt", [tx_hash])
            receipt = receipt_result.get("result")
            
            return {
                "transaction": transaction,
                "receipt": receipt,
                "status": "confirmed" if receipt else "pending"
            }
            
        except Exception as e:
            logger.error(f"Failed to get transaction status: {e}")
            return {"status": "unknown", "error": str(e)}
    
    def generate_wallet_info(self) -> Dict[str, Any]:
        """Generate wallet info for display and funding."""
        return {
            "is_initialized": self.is_initialized,
            "master_password_set": self.master_password is not None,
            "addresses": self.addresses,
            "endpoint": self.endpoint,
            "testnet_faucet": "https://faucet.testnet.tolar.io",  # Assumption
            "instructions": {
                "step1": "Create or open account",
                "step2": "Create new address", 
                "step3": "Fund address via testnet faucet",
                "step4": "Ready for real transactions"
            }
        }


# Utility functions for wallet management
async def create_demo_wallet(endpoint: str) -> TolarWallet:
    """Create a demo wallet for testing."""
    wallet = TolarWallet(endpoint)
    
    # Generate secure master password
    master_password = f"demo_wallet_{secrets.token_hex(16)}"
    
    try:
        # Create account
        await wallet.create_account(master_password)
        
        # Create demo address
        lock_password = f"lock_{secrets.token_hex(8)}"
        address = await wallet.create_new_address(
            name="demo_address",
            lock_password=lock_password,
            lock_hint="Demo address for DOME IED testing"
        )
        
        logger.info(f"Demo wallet created with address: {address}")
        return wallet
        
    except Exception as e:
        logger.error(f"Failed to create demo wallet: {e}")
        await wallet.close()
        raise


async def format_tolar_amount(atomic_amount: int) -> str:
    """Format atomic units to human-readable Tolar amount."""
    # Tolar has 18 decimal places (like Ethereum Wei)
    tolar_amount = atomic_amount / (10 ** 18)
    return f"{tolar_amount:.6f} TOL"