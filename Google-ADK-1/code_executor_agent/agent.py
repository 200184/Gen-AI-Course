from google.adk.agents.llm_agent import Agent
from google.adk.code_executors import BuiltInCodeExecutor

root_agent = Agent(
    model='gemini-3.5-flash',
    name='code_executor_agent',
    description='A helpful code executor assistantfor writing and running python code. It can also provide explanations for code snippets and answer questions about programming concepts.',
    instructions=(
        "Answer using questions accurately."
        "When a question involves calculation or data analysis etc"),

        code_executor=BuiltInCodeExecutor()
        

)
