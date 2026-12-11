# AutoBlog AI — Initial Streamlit Frontend

## Setup & Run

Make sure your FastAPI backend is running in one terminal:

```powershell
uvicorn autoblog.api.main:app --reload
```

Then in a second terminal (with `.venv` activated):

```powershell
pip install -e ".[ui]"
streamlit run ui/app.py
```

Open `http://localhost:8501` in your browser.
