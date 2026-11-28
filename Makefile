.PHONY: install test run app eval

install:
	pip install -e ".[app,dev]"

test:
	pytest -q

# full pipeline on the seed list
run:
	dcmap run --sites data/sites_seed.csv --out data/out

eval:
	dcmap evaluate --pred data/out/site_summary.csv --gold data/labels_gold.csv

app:
	streamlit run app/streamlit_app.py
