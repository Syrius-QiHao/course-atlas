"""Reproduce course chunks without altering their medical content.
Update the HTML/route-data/SW version before a later release.
"""
from pathlib import Path
import json
root=Path(__file__).resolve().parents[2]/'regional-anatomy-class'
text=(root/'study-update.js').read_text(encoding='utf-8-sig').strip()
prefix='Object.assign(window.STUDY_DATA,'
assert text.startswith(prefix) and text.endswith(');')
data=json.loads(text[len(prefix):-2])
core={k:v for k,v in data.items() if k not in ['questions','reviewNotes','knowledgeOriginal']}
for name,payload in [('study-index.js',core),('study-questions.js',{'questions':data['questions']}),('study-notes.js',{k:data[k] for k in ['reviewNotes','knowledgeOriginal']})]:
 (root/name).write_text('if(window.STUDY_DATA)Object.assign(window.STUDY_DATA,'+json.dumps(payload,ensure_ascii=False,separators=(',',':'))+');\n',encoding='utf8',newline=chr(10))
