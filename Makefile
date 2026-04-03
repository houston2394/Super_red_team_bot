.PHONY: help install test clean run lint format

help:
	@echo "Super_red_team_bot - Available commands:"
	@echo "  make install   - Install dependencies"
	@echo "  make test      - Run all tests with coverage"
	@echo "  make lint      - Run flake8 linter"
	@echo "  make format    - Auto-format code with black"
	@echo "  make clean     - Clean up cache files"
	@echo "  make run       - List available plugins"

install:
	pip install -r requirements.txt

test:
	python3 -m pytest tests/ -v --cov=. --cov-report=term-missing

lint:
	python3 -m flake8 bot.py recon/ plugins/ --max-line-length=100 --extend-ignore=E501

format:
	python3 -m black bot.py recon/ plugins/ --line-length=100

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache .coverage

run:
	python3 bot.py --list-plugins
