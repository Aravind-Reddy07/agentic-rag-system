from dotenv import load_dotenv
from langchain_community.document_loaders import WebBaseLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma

load_dotenv()   

urls=[
    "https://lilianweng.github.io/posts/2023-06-23-agent/",
    "https://lilianweng.github.io/posts/2023-03-15-prompt-engineering/",
    "https://lilianweng.github.io/posts/2023-10-25-adv-attack-llm/",
]

docs = [WebBaseLoader(url).load() for url in urls]
docs_list = [item for sublist in docs for item in sublist]
text_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(chunk_size=250, chunk_overlap=0)
chunks = text_splitter.split_documents(docs_list)

# vectorstore = Chroma.from_documents(
#     documents=chunks,
#     embedding=OpenAIEmbeddings(),
#     persist_directory="./.chroma",
#     collection_name="rag-chroma"
# )

retriever = Chroma(
    persist_directory="./.chroma",
    embedding_function=OpenAIEmbeddings(),
    collection_name="rag-chroma"
).as_retriever()
