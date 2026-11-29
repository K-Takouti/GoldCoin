from app.extensions.tools.range_tool import ExtensionRangeTool


class BaselineRegionTool(ExtensionRangeTool):
    def __init__(self, canvas):
        super().__init__(canvas, "baseline.region")
