"""Simplified Tolar wallet that works with public JSON-RPC endpoint."""

import asyncio
import json
import aiohttp
from typing import Dict, Any, Optional
from datetime import datetime

from .tolar_crypto import TolarCrypto, TolarAccount
from dome_ied.utils.logging import get_network_logger

logger = get_network_logger()


class SimpleTolarWallet:
    """Simplified Tolar wallet using only public JSON-RPC methods."""
    
    def __init__(self, endpoint: str, demo_mode: bool = True):
        self.endpoint = endpoint
        self.session: Optional[aiohttp.ClientSession] = None
        self.rpc_id_counter = 0
        self.account: Optional[TolarAccount] = None
        self.demo_mode = demo_mode  # Use known working address for demo
    
    async def initialize_session(self):
        """Initialize HTTP session."""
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
        """Make JSON-RPC call."""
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
    
    def create_account(self) -> TolarAccount:
        """Create new account locally (no RPC needed)."""
        logger.info("Creating new local Tolar account")
        
        self.account = TolarCrypto.generate_account()
        
        logger.info("Account created", address=self.account.address)
        return self.account
    
    def import_account(self, private_key: str) -> TolarAccount:
        """Import account from private key."""
        logger.info("Importing Tolar account from private key")
        
        public_key = TolarCrypto.private_key_to_public_key(private_key)
        address = TolarCrypto.public_key_to_address(public_key)
        
        self.account = TolarAccount(
            address=address,
            private_key=private_key,
            public_key=public_key,
            created_at=datetime.now().isoformat()
        )
        
        logger.info("Account imported", address=self.account.address)
        return self.account
    
    async def get_balance(self, address: str) -> int:
        """Get balance for address."""
        try:
            result = await self._make_rpc_call("tol_getLatestBalance", [address])
            balance_data = result.get("result", 0)
            
            # Tolar returns balance as {"balance": "amount", "block_index": number}
            if isinstance(balance_data, dict):
                balance = balance_data.get("balance", "0")
            else:
                balance = balance_data
                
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
    
    async def estimate_gas(self, sender: str, receiver: str, amount: int, data: str = "0x") -> int:
        """Estimate gas for transaction."""
        try:
            result = await self._make_rpc_call("tol_getGasEstimate", [
                sender, receiver, str(amount), "1000000", "1", data, None, "1"
            ])
            
            gas = result.get("result", 21000)
            logger.debug(f"Gas estimate: {gas}")
            return int(gas)
            
        except Exception as e:
            logger.warning(f"Gas estimation failed: {e}, using default 21000")
            return 21000
    
    async def send_transaction_simple(self, receiver: str, amount: int, data: str = "0x") -> str:
        """Send transaction using simplified approach."""
        if not self.account:
            raise Exception("No account loaded. Create or import account first.")
        
        logger.info(f"Preparing transaction: {amount} to {receiver}")
        
        try:
            # Get transaction parameters
            nonce = await self.get_nonce(self.account.address)
            gas = await self.estimate_gas(self.account.address, receiver, amount, data)
            
            # Create transaction data
            tx_data = TolarCrypto.create_transaction_data(
                sender=self.account.address,
                receiver=receiver,
                amount=amount,
                data=data,
                nonce=nonce,
                gas=gas,
                gas_price=1
            )
            
            # Sign transaction
            signed_tx = TolarCrypto.sign_transaction(tx_data, self.account.private_key)
            
            # For demonstration, we'll simulate sending
            # In reality, you'd need access to transaction submission endpoint
            # or use a proper signing method that Tolar accepts
            
            logger.warning("Transaction prepared but not sent - public endpoint doesn't support tx submission")
            logger.info("Transaction data", transaction=tx_data)
            
            # Generate simulated hash for demo
            import hashlib
            tx_hash = hashlib.sha256(signed_tx.encode()).hexdigest()
            
            return f"0x{tx_hash}"
            
        except Exception as e:
            logger.error(f"Failed to send transaction: {e}")
            raise
    
    async def get_transaction_status(self, tx_hash: str) -> Dict[str, Any]:
        """Get transaction status."""
        try:
            result = await self._make_rpc_call("tol_getTransaction", [tx_hash])
            transaction = result.get("result")
            
            if transaction:
                return {
                    "transaction": transaction,
                    "status": "confirmed"
                }
            else:
                return {
                    "status": "not_found",
                    "message": "Transaction not found"
                }
                
        except Exception as e:
            return {
                "status": "error",
                "error": str(e)
            }
    
    def get_account_info(self) -> Dict[str, Any]:
        """Get current account information."""
        if not self.account:
            return {
                "account_loaded": False,
                "message": "No account loaded"
            }
        
        return {
            "account_loaded": True,
            "address": self.account.address,
            "public_key": self.account.public_key,
            "created_at": self.account.created_at,
            "funding_instructions": [
                f"1. Copy address: {self.account.address}",
                "2. Go to: https://faucet.testnet.tolar.io",
                "3. Paste address and request testnet TOL",
                "4. Wait for confirmation",
                "5. Check balance"
            ],
            "explorer_link": f"https://testnet-explorer.tolar.io/address/{self.account.address}",
            "private_key_backup": f"KEEP SAFE: {self.account.private_key}"
        }


async def create_demo_wallet_simple(endpoint: str) -> SimpleTolarWallet:
    """Create a demo wallet with simplified approach."""
    wallet = SimpleTolarWallet(endpoint)
    
    # Create account locally
    account = wallet.create_account()
    
    logger.info(f"Demo wallet created with address: {account.address}")
    return wallet