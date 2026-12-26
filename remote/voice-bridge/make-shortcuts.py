"""iPhone のショートカット「クロード」「クロードの結果」を作る。
  python3 make-shortcuts.py http://<mini>:8765
  for n in クロード クロードの結果; do shortcuts sign --mode anyone --input "$n.unsigned.shortcut" --output "$n.shortcut"; done
署名した .shortcut を iCloud Drive に置き、iPhone のファイル App から開いて追加する（2026-12-26。実機での取り込みは未検証）。"""
import plistlib, uuid
import sys
BASE = sys.argv[1].rstrip("/")  # 例: http://<Mac mini の MagicDNS 名>:8765（公開リポに書かない）
def tok(out_uuid, name):
    return {"Value": {"string": "\ufffc", "attachmentsByRange": {"{0, 1}": {"OutputUUID": out_uuid, "Type": "ActionOutput", "OutputName": name}}},
            "WFSerializationType": "WFTextTokenString"}
def txt(s): return {"Value": {"string": s}, "WFSerializationType": "WFTextTokenString"}
def wf(actions):
    return {"WFWorkflowActions": actions, "WFWorkflowClientVersion": "2607.0.2", "WFWorkflowMinimumClientVersion": 900,
            "WFWorkflowMinimumClientVersionString": "900",
            "WFWorkflowIcon": {"WFWorkflowIconStartColor": 4282601983, "WFWorkflowIconGlyphNumber": 59511},
            "WFWorkflowImportQuestions": [], "WFWorkflowTypes": [], "WFWorkflowInputContentItemClasses": [],
            "WFWorkflowHasShortcutInputVariables": False, "WFQuickActionSurfaces": []}
u1, u2 = str(uuid.uuid4()).upper(), str(uuid.uuid4()).upper()
ask = wf([
  {"WFWorkflowActionIdentifier": "is.workflow.actions.dictatetext", "WFWorkflowActionParameters": {"UUID": u1}},
  {"WFWorkflowActionIdentifier": "is.workflow.actions.downloadurl", "WFWorkflowActionParameters": {
     "UUID": u2, "WFURL": BASE + "/ask", "WFHTTPMethod": "POST", "WFHTTPBodyType": "JSON",
     "WFJSONValues": {"Value": {"WFDictionaryFieldValueItems": [
        {"WFItemType": 0, "WFKey": txt("text"), "WFValue": tok(u1, "Dictated Text")}]}, "WFSerializationType": "WFDictionaryFieldValue"}}},
  {"WFWorkflowActionIdentifier": "is.workflow.actions.speaktext", "WFWorkflowActionParameters": {"WFText": tok(u2, "Contents of URL")}},
])
u3 = str(uuid.uuid4()).upper()
last = wf([
  {"WFWorkflowActionIdentifier": "is.workflow.actions.downloadurl", "WFWorkflowActionParameters": {"UUID": u3, "WFURL": BASE + "/last"}},
  {"WFWorkflowActionIdentifier": "is.workflow.actions.speaktext", "WFWorkflowActionParameters": {"WFText": tok(u3, "Contents of URL")}},
])
for name, d in (("クロード", ask), ("クロードの結果", last)):
    with open(name + ".unsigned.shortcut", "wb") as f: plistlib.dump(d, f, fmt=plistlib.FMT_BINARY)
