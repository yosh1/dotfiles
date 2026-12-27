"""iPhone のショートカット「ティム」「ティムの結果」「Claude に渡す」（12/27 に「クロード」→「相棒」→「ティム」と改名。「クロード」だと Siri が Claude アプリや検索に回すため。名前は改野が決めた）（共有シート・2026-12-27）を作る。
  python3 make-shortcuts.py http://<mini>:8765
  for n in ティム ティムの結果 "Claude に渡す"; do shortcuts sign --mode anyone --input "$n.unsigned.shortcut" --output "$n.shortcut"; done
署名した .shortcut を iCloud Drive に置き、iPhone のファイル App から開いて追加する（2026-12-26。実機での取り込みは未検証）。"""
import plistlib, uuid
import sys
BASE = sys.argv[1].rstrip("/")  # 例: http://<Mac mini の MagicDNS 名>:8765（公開リポに書かない）
def tok(out_uuid, name):
    return {"Value": {"string": "\ufffc", "attachmentsByRange": {"{0, 1}": {"OutputUUID": out_uuid, "Type": "ActionOutput", "OutputName": name}}},
            "WFSerializationType": "WFTextTokenString"}
# 端末の言語が英語でも日本語で聞き取り・読み上げる（12/27。英語の声で日本語を読んでいた）
JA = {"WFSpeakTextLanguage": "ja-JP"}
def txt(s): return {"Value": {"string": s}, "WFSerializationType": "WFTextTokenString"}
def wf(actions):
    return {"WFWorkflowActions": actions, "WFWorkflowClientVersion": "2607.0.2", "WFWorkflowMinimumClientVersion": 900,
            "WFWorkflowMinimumClientVersionString": "900",
            "WFWorkflowIcon": {"WFWorkflowIconStartColor": 4282601983, "WFWorkflowIconGlyphNumber": 59511},
            "WFWorkflowImportQuestions": [], "WFWorkflowTypes": [], "WFWorkflowInputContentItemClasses": [],
            "WFWorkflowHasShortcutInputVariables": False, "WFQuickActionSurfaces": []}
u1, u2 = str(uuid.uuid4()).upper(), str(uuid.uuid4()).upper()
ask = wf([
  {"WFWorkflowActionIdentifier": "is.workflow.actions.dictatetext", "WFWorkflowActionParameters": {"UUID": u1, "WFSpeechLanguage": "ja-JP"}},
  {"WFWorkflowActionIdentifier": "is.workflow.actions.downloadurl", "WFWorkflowActionParameters": {
     "UUID": u2, "WFURL": BASE + "/ask", "WFHTTPMethod": "POST", "WFHTTPBodyType": "JSON",
     "WFJSONValues": {"Value": {"WFDictionaryFieldValueItems": [
        {"WFItemType": 0, "WFKey": txt("text"), "WFValue": tok(u1, "Dictated Text")}]}, "WFSerializationType": "WFDictionaryFieldValue"}}},
  {"WFWorkflowActionIdentifier": "is.workflow.actions.speaktext", "WFWorkflowActionParameters": {**JA, "WFText": tok(u2, "Contents of URL")}},
])
u3 = str(uuid.uuid4()).upper()
last = wf([
  {"WFWorkflowActionIdentifier": "is.workflow.actions.downloadurl", "WFWorkflowActionParameters": {"UUID": u3, "WFURL": BASE + "/last"}},
  {"WFWorkflowActionIdentifier": "is.workflow.actions.speaktext", "WFWorkflowActionParameters": {**JA, "WFText": tok(u3, "Contents of URL")}},
])
# 共有シート：渡されたもの（写真・PDF・ファイル・URL・文字）を 1 件ずつ POST /drop に本文として送り、最後の返事を通知に出す
def var(name): return {"Value": {"Type": "Variable", "VariableName": name}, "WFSerializationType": "WFTextTokenAttachment"}
g, u4, u5 = str(uuid.uuid4()).upper(), str(uuid.uuid4()).upper(), str(uuid.uuid4()).upper()
share = wf([
  {"WFWorkflowActionIdentifier": "is.workflow.actions.repeat.each", "WFWorkflowActionParameters": {
     "GroupingIdentifier": g, "WFControlFlowMode": 0,
     "WFInput": {"Value": {"Type": "ExtensionInput"}, "WFSerializationType": "WFTextTokenAttachment"}}},
  {"WFWorkflowActionIdentifier": "is.workflow.actions.downloadurl", "WFWorkflowActionParameters": {
     "UUID": u4, "WFURL": BASE + "/drop", "WFHTTPMethod": "POST", "WFHTTPBodyType": "File",
     "WFRequestVariable": var("Repeat Item")}},
  {"WFWorkflowActionIdentifier": "is.workflow.actions.repeat.each", "WFWorkflowActionParameters": {
     "GroupingIdentifier": g, "WFControlFlowMode": 2, "UUID": u5}},
  {"WFWorkflowActionIdentifier": "is.workflow.actions.notification", "WFWorkflowActionParameters": {
     "WFNotificationActionTitle": "Claude", "WFNotificationActionBody": tok(u4, "Contents of URL")}},
])
share["WFWorkflowTypes"] = ["ActionExtension"]
share["WFWorkflowHasShortcutInputVariables"] = True
share["WFWorkflowInputContentItemClasses"] = [
  "WFImageContentItem", "WFPDFContentItem", "WFGenericFileContentItem", "WFURLContentItem",
  "WFStringContentItem", "WFRichTextContentItem", "WFSafariWebPageContentItem"]
share["WFWorkflowIcon"] = {"WFWorkflowIconStartColor": 4282601983, "WFWorkflowIconGlyphNumber": 59446}
for name, d in (("ティム", ask), ("ティムの結果", last), ("Claude に渡す", share)):
    with open(name + ".unsigned.shortcut", "wb") as f: plistlib.dump(d, f, fmt=plistlib.FMT_BINARY)
