# -*- coding: utf-8 -*-
"""
State Manager for ReAct Executor
Handles saving and loading of conversation state (messages) to allow for
resumability (checkpoints) and traceability (audit logs).
"""
import os
import json
import time
from datetime import datetime
from pathlib import Path

class StateManager:
    def __init__(self, base_dir: str = "workspaces"):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        
    def create_new_task(self, task_name: str = None) -> str:
        """Create a new workspace directory and return the task_id (workspace name)"""
        task_id = task_name if task_name else f"task_{int(time.time())}"
        task_dir = self.base_dir / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        # Create hidden .state directory for internal logs
        (task_dir / ".state").mkdir(exist_ok=True)
        return task_id
        
    def save_checkpoint(self, task_id: str, messages: list):
        """Save the current messages array to a checkpoint file"""
        state_dir = self.base_dir / task_id / ".state"
        state_dir.mkdir(parents=True, exist_ok=True)
        checkpoint_path = state_dir / "checkpoint.json"
        
        with open(checkpoint_path, 'w', encoding='utf-8') as f:
            json.dump(messages, f, ensure_ascii=False, indent=2)
            
    def load_checkpoint(self, task_id: str) -> list:
        """Load the messages array from a checkpoint file"""
        checkpoint_path = self.base_dir / task_id / ".state" / "checkpoint.json"
        
        # Fallback for old tasks that didn't have .state
        if not checkpoint_path.exists():
            checkpoint_path = self.base_dir / task_id / "checkpoint.json"
            
        if not checkpoint_path.exists():
            raise FileNotFoundError(f"No checkpoint found for task {task_id}")
            
        with open(checkpoint_path, 'r', encoding='utf-8') as f:
            return json.load(f)
            
    def get_latest_task_id(self) -> str:
        """Return the task_id of the most recently created/modified workspace"""
        if not self.base_dir.exists():
            return None
        
        task_dirs = [d for d in self.base_dir.iterdir() if d.is_dir()]
        if not task_dirs:
            return None
            
        # Sort by modification time descending
        latest_dir = max(task_dirs, key=lambda d: d.stat().st_mtime)
        return latest_dir.name
            
    def log_audit(self, task_id: str, action_type: str, details: str):
        """Append an entry to the audit log for traceability"""
        state_dir = self.base_dir / task_id / ".state"
        state_dir.mkdir(parents=True, exist_ok=True)
        audit_path = state_dir / "audit.log"
        
        timestamp = datetime.now().isoformat(sep=' ', timespec='seconds')
        log_entry = f"[{timestamp}] [{action_type}] {details}\n"
        
        with open(audit_path, 'a', encoding='utf-8') as f:
            f.write(log_entry)
