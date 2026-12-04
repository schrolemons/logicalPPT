"""Find registered wording in printed text, preserving every character and its order."""
import re

NOMINAL_ENDINGS = ("器", "模块", "模型", "开销", "误差", "目标", "成本", "过程", "条件", "端", "函数", "空间", "结果", "时间", "分布", "率")

class Vocabulary:
    def __init__(self, lexicon):
        self.terms = {row["word"]: (kind, key)
                      for bank, kind in (("verbs", "v"), ("nouns", "n"))
                      for key, row in lexicon.get(bank, {}).items()
                      if isinstance(row, dict) and row.get("word")}
        alternatives = []
        for word in sorted(self.terms, key=len, reverse=True):
            left = r"(?<![A-Za-z0-9_])" if word[0].isascii() and word[0].isalnum() else ""
            right = r"(?![A-Za-z0-9_])" if word[-1].isascii() and word[-1].isalnum() else ""
            alternatives.append(left + re.escape(word) + right)
        self.pattern = re.compile("|".join(alternatives)) if alternatives else None

    def highlight(self, text):
        result, cursor = [], 0
        for match in self.pattern.finditer(text) if self.pattern else ():
            kind, key = self.terms[match.group()]
            if kind == "v" and text[match.end():].startswith(NOMINAL_ENDINGS):
                continue
            if match.start() > cursor:
                result.append({"text": text[cursor:match.start()]})
            result.append({"text": match.group(), "pos": kind, "id": key})
            cursor = match.end()
        if cursor < len(text):
            result.append({"text": text[cursor:]})
        return result
