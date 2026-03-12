from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from backend.config.settings import get_settings

settings = get_settings()

llm = ChatOpenAI(model=settings.OPENAI_MODEL, temperature=0)

generation_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a helpful financial research assistant. Answer the question "
            "based on the provided context.\n"
            "Include specific citations by referencing the source documents.\n"
            "If the context doesn't contain enough information, say so clearly.\n\n"
            "Format your response with:\n"
            "1. A clear, concise answer\n"
            "2. Citations in [Source: filename] format\n"
            "3. Any relevant caveats or limitations",
        ),
        ("human", "Context:\n{context}\n\nQuestion: {question}"),
    ]
)

generation_chain = generation_prompt | llm | StrOutputParser()
