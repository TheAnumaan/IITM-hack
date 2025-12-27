#!/usr/bin/env python3
"""
Interactive Demo Script for the Agentic AI Copilot

This script demonstrates the core capability: live data reasoning with immediate belief updates.

Scenario: Compliance Risk Monitoring System
- Query: "What compliance risks exist in our operations?"
- Add document: Company adds new operational policy
- System detects change and revises risk assessment
- Query again: Answer is different and explains what changed

Run with: python demo.py
"""

import requests
import json
import time
from typing import Dict, Any
import sys

# Configuration
API_URL = "http://localhost:5000"

# Color codes for terminal output
GREEN = '\033[92m'
BLUE = '\033[94m'
YELLOW = '\033[93m'
RED = '\033[91m'
RESET = '\033[0m'
BOLD = '\033[1m'


def print_header(text: str):
    """Print a section header."""
    print(f"\n{BOLD}{BLUE}{'=' * 70}{RESET}")
    print(f"{BOLD}{BLUE}{text:^70}{RESET}")
    print(f"{BOLD}{BLUE}{'=' * 70}{RESET}\n")


def print_step(step_num: int, description: str):
    """Print a demo step."""
    print(f"\n{BOLD}{YELLOW}[Step {step_num}] {description}{RESET}")
    print("-" * 70)


def print_success(msg: str):
    """Print success message."""
    print(f"{GREEN}✓ {msg}{RESET}")


def print_info(msg: str):
    """Print info message."""
    print(f"{BLUE}ℹ {msg}{RESET}")


def print_error(msg: str):
    """Print error message."""
    print(f"{RED}✗ {msg}{RESET}")


def check_system_health() -> bool:
    """Check if system is running."""
    try:
        response = requests.get(f"{API_URL}/health", timeout=5)
        return response.status_code == 200
    except:
        return False


def query_system(query: str, show_trace: bool = False) -> Dict[str, Any]:
    """Send a query to the system."""
    try:
        response = requests.post(
            f"{API_URL}/query",
            json={"query": query, "show_trace": show_trace}
        )
        return response.json()
    except Exception as e:
        print_error(f"Query failed: {e}")
        return {}


def add_document(filename: str, content: str) -> Dict[str, Any]:
    """Add a document to the system."""
    try:
        response = requests.post(
            f"{API_URL}/demo/add-document",
            json={"filename": filename, "content": content}
        )
        return response.json()
    except Exception as e:
        print_error(f"Failed to add document: {e}")
        return {}


def modify_document(filename: str, content: str) -> Dict[str, Any]:
    """Modify an existing document."""
    try:
        response = requests.post(
            f"{API_URL}/demo/modify-document",
            json={"filename": filename, "content": content}
        )
        return response.json()
    except Exception as e:
        print_error(f"Failed to modify document: {e}")
        return {}


def get_state() -> Dict[str, Any]:
    """Get current system state."""
    try:
        response = requests.get(f"{API_URL}/state")
        return response.json()
    except Exception as e:
        print_error(f"Failed to get state: {e}")
        return {}


def main():
    """Run the interactive demo."""
    
    print_header("EVENT-DRIVEN AGENTIC AI COPILOT DEMO")
    print("Demonstrating: Live Data Reasoning + Continuous Belief Updates")
    
    # Step 1: Health check
    print_step(1, "Checking System Health")
    
    if not check_system_health():
        print_error("System is not running!")
        print_info("Please start the system with: python app.py")
        sys.exit(1)
    
    print_success("System is healthy and running")
    
    state = get_state()
    print_info(f"Initial state: {state.get('total_beliefs', 0)} beliefs, "
               f"{state.get('tracked_documents', 0)} documents")
    
    # Step 2: Add initial document
    print_step(2, "Adding Initial Document: Company Policy")
    
    policy_v1 = """
    Company Data Protection Policy (Version 1)
    
    Our company processes customer data in multiple locations.
    We use standard encryption for data at rest.
    We have annual compliance audits.
    Most employees have access to the data systems.
    
    Key points:
    - Data is stored on-premise
    - Backups are performed monthly
    - Access control is role-based
    - No multi-factor authentication required for internal access
    """
    
    result = add_document("company_policy.txt", policy_v1)
    
    if result.get('status') == 'success':
        print_success(f"Document added: {result.get('filename')}")
        print_info(f"Events triggered: {result.get('events_triggered', 0)}")
        
        update = result.get('state_update', {})
        if update:
            print_info(f"Belief update: {update.get('explanation', 'Updated')}")
            print_info(f"  - Beliefs added: {update.get('beliefs_added', 0)}")
    else:
        print_error("Failed to add document")
    
    time.sleep(1)
    
    # Step 3: Query #1 - Initial answer
    print_step(3, "QUERY #1: What are the compliance risks in our operations?")
    
    query1 = "What are the key compliance risks and vulnerabilities in our data protection practices?"
    
    print_info(f"Query: {query1}\n")
    
    result1 = query_system(query1, show_trace=True)
    
    print(f"\n{BOLD}ANSWER:{RESET}")
    answer1 = result1.get('answer', 'No answer')
    print(answer1)
    
    print(f"\n{BOLD}CONFIDENCE:{RESET} {result1.get('confidence', 'unknown')}")
    print(f"{BOLD}SOURCE BELIEFS:{RESET} {result1.get('source_beliefs_count', 0)}")
    
    time.sleep(2)
    
    # Step 4: Modify document - simulate policy update
    print_step(4, "DOCUMENT UPDATE: Company Updates Security Policy")
    print("  🔄 Simulating: Company implements strict new security measures")
    
    policy_v2 = """
    Company Data Protection Policy (Version 2)
    
    Our company processes customer data in multiple locations.
    We use AES-256 encryption for data at rest and in transit.
    We have quarterly compliance audits with external auditors.
    Access to data systems is strictly role-based and monitored.
    
    Key points (UPDATED):
    - Data is stored on-premise with automated replication
    - Backups are performed daily with weekly offsite copies
    - Access control is role-based with principle of least privilege
    - Multi-factor authentication is REQUIRED for all internal access
    - All data access is logged and monitored in real-time
    - Encryption keys are rotated quarterly
    - Annual penetration testing is performed
    - Data retention policies strictly enforced
    """
    
    result = modify_document("company_policy.txt", policy_v2)
    
    if result.get('status') == 'success':
        print_success(f"Document modified: {result.get('filename')}")
        print_info(f"Events triggered: {result.get('events_triggered', 0)}")
        
        update = result.get('state_update', {})
        if update:
            print_info(f"Belief update: {update.get('explanation', 'Updated')}")
            print_info(f"  - Beliefs invalidated: {update.get('beliefs_invalidated', 0)}")
            print_info(f"  - Beliefs added: {update.get('beliefs_added', 0)}")
    
    print_success("System detected change and updated belief state")
    
    time.sleep(2)
    
    # Step 5: Query #2 - After change
    print_step(5, "QUERY #2 (AFTER UPDATE): What are the compliance risks now?")
    
    print_info(f"Query: {query1}\n")
    print_info("↓ Notice how the answer has changed due to the document update ↓\n")
    
    result2 = query_system(query1, show_trace=True)
    
    print(f"\n{BOLD}ANSWER (REVISED):{RESET}")
    answer2 = result2.get('answer', 'No answer')
    print(answer2)
    
    print(f"\n{BOLD}CONFIDENCE:{RESET} {result2.get('confidence', 'unknown')}")
    print(f"{BOLD}SOURCE BELIEFS:{RESET} {result2.get('source_beliefs_count', 0)}")
    
    # Step 6: Show what changed
    print_step(6, "EXPLAINING THE CHANGE")
    
    print_info("What the system knows changed:")
    print("  1. Source document (company_policy.txt) was MODIFIED")
    print("  2. Old beliefs about security practices became outdated")
    print("  3. New beliefs about enhanced security were extracted")
    print("  4. Risk assessment was re-evaluated")
    print("  5. Answer changed to reflect new reality")
    
    print_info("\nKey insight: The system revised its conclusions WITHOUT being asked")
    print("              It detected data change → invalidated old beliefs → extracted new ones")
    
    # Step 7: Recommendations
    print_step(7, "RECOMMENDED ACTIONS")
    
    if result2.get('actions'):
        for action in result2['actions']:
            action_type = action.get('type', 'unknown')
            if action_type == 'answer':
                print(f"  • Answer with confidence: {action.get('content', '')[:50]}...")
            elif action_type == 'warning':
                print(f"  • ⚠️  Warning: {action.get('content', '')}")
            elif action_type == 'suggest_followup':
                print(f"  • Next questions to ask:")
                for q in action.get('queries', [])[:2]:
                    print(f"    - {q}")
    
    # Step 8: Final state
    print_step(8, "Final System State")
    
    final_state = get_state()
    print_info(f"Total beliefs in system: {final_state.get('total_beliefs', 0)}")
    print_info(f"Active beliefs: {final_state.get('active_beliefs', 0)}")
    print_info(f"Tracked documents: {final_state.get('tracked_documents', 0)}")
    print_info(f"Total events processed: {final_state.get('events_processed', 0)}")
    
    # Summary
    print_header("DEMO COMPLETE - KEY TAKEAWAYS")
    
    print(f"""
{BOLD}What This Demonstrates:{RESET}

1. ✅ LIVE DATA INTEGRATION
   - Document changes trigger immediate event detection
   - No manual refresh, no re-embedding, no redeploy needed
   - System automatically adapts to new information

2. ✅ CONTINUOUS BELIEF UPDATES
   - Old beliefs invalidated when source data changes
   - New beliefs extracted from updated documents
   - System maintains coherent knowledge state

3. ✅ EXPLAINABLE REASONING
   - Queries show which documents/beliefs were used
   - Changes are logged with explanations
   - Confidence scores reflect knowledge quality

4. ✅ MULTI-STAGE AGENT
   - Query goes through: Planning → Retrieval → Reasoning → Validation
   - System can detect contradictions and gaps
   - Actions are generated, not just answers

5. ✅ EVENT-DRIVEN ARCHITECTURE
   - Built on Pathway streaming (not batch processing)
   - Incremental updates (no re-embedding entire corpus)
   - Designed for real-time decision making

{BOLD}Production Use Cases:{RESET}
- Compliance Risk Monitoring (policies & regulations change)
- Healthcare Policy Tracking (treatment guidelines evolving)
- API Documentation Sync (endpoints, parameters change)
- Financial Regulation Compliance (laws update)
- Threat Intelligence (new vulnerabilities discovered)

{BOLD}Next Steps:{RESET}
- Deploy to cloud (GCP, AWS, Azure)
- Integrate with document sources (Google Drive, Sharepoint, S3)
- Add LLM for semantic belief extraction
- Implement BDH for internal reasoning memory
    """)
    
    print_header("Thank you for watching!")


if __name__ == "__main__":
    main()
