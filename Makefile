.PHONY: help install run demo ui clean test

help:
	@echo "Agentic AI Copilot - Quick Commands"
	@echo "===================================="
	@echo ""
	@echo "make install    - Install dependencies"
	@echo "make run        - Start the API server"
	@echo "make demo       - Run interactive demo (in another terminal)"
	@echo "make ui         - Start Streamlit UI (in another terminal)"
	@echo "make test       - Run basic tests"
	@echo "make clean      - Clean temporary files"
	@echo "make help       - Show this help"
	@echo ""
	@echo "Example workflow:"
	@echo "  1. Terminal 1: make install && make run"
	@echo "  2. Terminal 2: make demo"
	@echo "  3. Terminal 3: make ui"

install:
	@echo "Installing dependencies..."
	pip install -r requirements.txt
	@echo "✓ Installation complete"

run:
	@echo "Starting Agentic AI Copilot API..."
	python app.py

demo:
	@echo "Running interactive demo..."
	python demo.py

ui:
	@echo "Starting Streamlit UI..."
	streamlit run ui.py

test:
	@echo "Testing system components..."
	python -c "from belief_state import BeliefState; print('✓ belief_state.py OK')"
	python -c "from pathway_pipeline import DocumentStreamProcessor; print('✓ pathway_pipeline.py OK')"
	python -c "from agent import EventDrivenAgent; print('✓ agent.py OK')"
	@echo ""
	@echo "Running API health check..."
	sleep 2
	curl -s http://localhost:5000/health | python -m json.tool

clean:
	@echo "Cleaning temporary files..."
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name ".DS_Store" -delete
	rm -rf /tmp/copilot_data 2>/dev/null || true
	@echo "✓ Clean complete"
