from app.agent.tools.case_tools import CASE_TOOLS
from app.agent.tools.email_tools import EMAIL_TOOLS
from app.agent.tools.legal_tools import LEGAL_TOOLS
from app.agent.tools.sales_tools import SALES_TOOLS

TOOLS: list = [*EMAIL_TOOLS, *CASE_TOOLS, *SALES_TOOLS, *LEGAL_TOOLS]
