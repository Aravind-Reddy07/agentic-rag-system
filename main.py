from dotenv import load_dotenv
from graph.graph import app

load_dotenv()

if __name__ == "__main__":
    result=app.invoke({"question":"How to make pizza?"})
    print(result["generation"])