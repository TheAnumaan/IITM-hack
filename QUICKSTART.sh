#!/usr/bin/env bash
# Quick Start Guide for Agentic AI Copilot
# =========================================
# This script helps judges and evaluators quickly start the system

set -e

WORKSPACE="/Users/anumaanwhig/Desktop/iitmadras"
COPILOT_DIR="$WORKSPACE/agentic-copilot"

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║   AGENTIC AI COPILOT - QUICK START                            ║"
echo "║   Event-Driven Reasoning with Continuous Belief Updates      ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

# Check Python
echo "1️⃣  Checking Python installation..."
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 not found. Please install Python 3.10+"
    exit 1
fi
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
echo "✅ Python $PYTHON_VERSION found"
echo ""

# Navigate to copilot directory
cd "$COPILOT_DIR"
echo "📁 Working directory: $COPILOT_DIR"
echo ""

# Install dependencies
echo "2️⃣  Installing dependencies..."
if [ ! -d "venv" ]; then
    echo "   Creating virtual environment..."
    python3 -m venv venv
    source venv/bin/activate
    pip install --upgrade pip > /dev/null 2>&1
else
    source venv/bin/activate
fi

echo "   Installing packages from requirements.txt..."
pip install -r requirements.txt > /dev/null 2>&1
echo "✅ Dependencies installed"
echo ""

# List all files
echo "3️⃣  Project structure:"
ls -lah *.py *.md *.txt 2>/dev/null | grep -E "\.(py|md|txt)$" | awk '{print "   " $9}'
echo ""

# Show how to run
echo "4️⃣  Starting the system..."
echo ""
echo "   TERMINAL 1 - Start API Server:"
echo "   ───────────────────────────────"
echo "   $ cd $COPILOT_DIR"
echo "   $ python app.py"
echo ""
echo "   You should see:"
echo "   [INIT] System ready!"
echo "   [API] Starting REST API on http://localhost:5000"
echo ""

echo "   TERMINAL 2 - Run Interactive Demo (after server starts):"
echo "   ──────────────────────────────────────────────────────"
echo "   $ cd $COPILOT_DIR"
echo "   $ python demo.py"
echo ""
echo "   The demo will:"
echo "   ✓ Show initial compliance risk assessment"
echo "   ✓ Add updated policy document"
echo "   ✓ Detect change and update beliefs"
echo "   ✓ Show revised risk assessment (DIFFERENT!)"
echo "   ✓ Explain what changed and why"
echo ""

echo "   TERMINAL 3 - Launch Web UI (optional):"
echo "   ───────────────────────────────────────"
echo "   $ cd $COPILOT_DIR"
echo "   $ pip install streamlit"
echo "   $ streamlit run ui.py"
echo "   Opens: http://localhost:8501"
echo ""

# Test if system is already running
echo "5️⃣  Quick test..."
if curl -s http://localhost:5000/health > /dev/null 2>&1; then
    echo "✅ System is already running!"
    echo ""
    echo "You can immediately:"
    echo "   $ python demo.py"
else
    echo "⚠️  System not running yet"
    echo ""
    echo "Start with: python app.py"
fi

echo ""
echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  READY TO DEMO!                                                ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""
echo "Key files to review:"
echo "  📖 README.md           → Full documentation"
echo "  🏗️  ARCHITECTURE.md    → System design deep dive"
echo "  🐍 belief_state.py     → Core data structures"
echo "  🤖 agent.py            → 6-stage reasoning engine"
echo "  🚀 app.py              → REST API server"
echo "  🎬 demo.py             → Interactive demonstration"
echo ""
echo "Demo scenario: Compliance Risk Monitoring"
echo "  • Question 1: \"What compliance risks exist?\""
echo "  • Action: Add updated security policy"
echo "  • System: Detects change, updates beliefs"
echo "  • Question 2: Same question → DIFFERENT ANSWER"
echo "  • Magic: Automatic reasoning update!"
echo ""
