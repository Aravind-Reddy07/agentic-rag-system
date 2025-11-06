from langchain import hub
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.output_parsers import StrOutputParser


load_dotenv()

llm=ChatOpenAI(model="gpt-4-turbo",temperature=0)

prompt=hub.pull("rlm/rag-prompt")

generation_chain=prompt | llm | StrOutputParser()