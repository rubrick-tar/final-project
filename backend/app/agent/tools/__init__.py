from app.agent.tools.case_tools import CASE_TOOLS
from app.agent.tools.email_tools import EMAIL_TOOLS
from app.agent.tools.task_tools import TASK_TOOLS

TOOLS: list = [*EMAIL_TOOLS, *CASE_TOOLS, *TASK_TOOLS]
