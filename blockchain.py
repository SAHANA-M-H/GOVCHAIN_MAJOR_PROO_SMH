import hashlib
import json
from datetime import datetime

class Block:
    def __init__(self, index, timestamp, data, previous_hash):
        self.index = index
        self.timestamp = timestamp
        self.data = data
        self.previous_hash = previous_hash
        self.hash = self.calculate_hash()
    
    def calculate_hash(self):
        """Calculate SHA-256 hash of the block"""
        block_string = json.dumps({
            "index": self.index,
            "timestamp": self.timestamp,
            "data": self.data,
            "previous_hash": self.previous_hash
        }, sort_keys=True, default=str)
        return hashlib.sha256(block_string.encode()).hexdigest()

class Blockchain:
    def __init__(self):
        self.chain = []
        self.pending_transactions = []
        # Create genesis block
        self.create_block(data="Genesis Block", previous_hash="0")
    
    def create_block(self, data, previous_hash):
        """Create and add a new block to the chain"""
        index = len(self.chain)
        timestamp = datetime.utcnow().isoformat()
        block = Block(index, timestamp, data, previous_hash)
        self.chain.append(block)
        return block
    
    def add_block(self, data):
        """Add a new block with transaction data"""
        if len(self.chain) == 0:
            previous_hash = "0"
        else:
            previous_hash = self.chain[-1].hash
        
        self.create_block(data, previous_hash)
    
    def is_chain_valid(self):
        """Validate the integrity of the blockchain"""
        for i in range(1, len(self.chain)):
            current_block = self.chain[i]
            previous_block = self.chain[i - 1]
            
            # Verify current block's hash
            if current_block.hash != current_block.calculate_hash():
                return False
            
            # Verify chain linkage
            if current_block.previous_hash != previous_block.hash:
                return False
        
        return True
    
    def get_chain(self):
        """Return the entire blockchain"""
        return self.chain
    
    def get_block(self, index):
        """Get a specific block by index"""
        if 0 <= index < len(self.chain):
            return self.chain[index]
        return None

class GovernmentProject:
    """Represents a government-funded project"""
    def __init__(self, project_id, project_name, total_budget):
        self.project_id = project_id
        self.project_name = project_name
        self.total_budget = total_budget
        self.released_amount = 0.0
        self.milestones = [
            "Foundation & Planning",
            "Design & Approval",
            "Phase 1 Construction",
            "Phase 2 Construction",
            "Phase 3 Completion",
            "Quality Assurance",
            "Handover"
        ]
        self.completed_milestones = []
        self.creation_date = datetime.utcnow().isoformat()
    
    def release_funds(self, milestone):
        """Release funds for a completed milestone"""
        if milestone not in self.milestones:
            return "Invalid milestone"
        
        if milestone in self.completed_milestones:
            return "Milestone already completed"
        
        if self.total_budget <= 0:
            return "Invalid budget"

        # Calculate remaining unreleased budget with currency-safe rounding
        remaining = round(self.total_budget - self.released_amount, 2)
        if remaining <= 0:
            return "Insufficient budget"

        # If this is the final milestone, allocate exactly the remaining budget to prevent floating point drift
        if len(self.completed_milestones) == len(self.milestones) - 1:
            funds_per_milestone = remaining
        else:
            funds_per_milestone = round(self.total_budget / len(self.milestones), 2)
            if funds_per_milestone > remaining:
                funds_per_milestone = remaining

        self.released_amount = round(self.released_amount + funds_per_milestone, 2)
        self.completed_milestones.append(milestone)
        
        return funds_per_milestone
    
    def get_progress(self):
        """Get project progress as percentage"""
        if self.total_budget == 0:
            return 0
        return round((self.released_amount / self.total_budget) * 100, 2)
    
    def get_status(self):
        """Get project status"""
        progress = self.get_progress()
        if progress >= 100:
            return "COMPLETED"
        elif progress >= 50:
            return "IN_PROGRESS"
        else:
            return "PENDING"

class Contractor:
    """Represents a contractor executing a project"""
    def __init__(self, project_id, name):
        self.project_id = project_id
        self.name = name
        self.balance = 0.0
        self.transactions = []
        self.registration_date = datetime.utcnow().isoformat()
    
    def receive_funds(self, amount):
        """Contractor receives funds from government"""
        if amount <= 0:
            return "Invalid amount"
        
        self.balance = round(self.balance + amount, 2)
        transaction = {
            "type": "RECEIVED",
            "amount": amount,
            "timestamp": datetime.utcnow().isoformat(),
            "description": "Milestone funds released"
        }
        self.transactions.append(transaction)
        return {"status": "success", "new_balance": self.balance}
    
    def make_payment(self, recipient, amount):
        """Contractor makes a payment (for labor, materials, etc.)"""
        if amount <= 0:
            return "Invalid amount"
        
        if amount > self.balance:
            return "Insufficient funds"
        
        self.balance = round(self.balance - amount, 2)
        transaction = {
            "type": "PAYMENT",
            "to": recipient,
            "amount": amount,
            "timestamp": datetime.utcnow().isoformat(),
            "description": f"Payment to {recipient}"
        }
        self.transactions.append(transaction)
        return {
            "status": "success",
            "recipient": recipient,
            "amount": amount,
            "remaining_balance": self.balance,
            "timestamp": transaction["timestamp"]
        }
    
    def get_transaction_history(self):
        """Get all transactions for this contractor"""
        return self.transactions
    
    def get_balance(self):
        """Get current balance"""
        return self.balance
