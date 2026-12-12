from app.agent.tools.case_tools import CASE_TOOLS
from app.agent.tools.email_tools import EMAIL_TOOLS

TOOLS: list = [*EMAIL_TOOLS, *CASE_TOOLS]
