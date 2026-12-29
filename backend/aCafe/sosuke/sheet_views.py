"""
情報提供書のAPI。どれも anon_id が持ち主と一致するときだけ応じる(他人のものは 404)。

GET    sheets/?anon_id=          自分の情報提供書の一覧
POST   sheets/                   会話から下書きを作る {anon_id, days?}
GET    sheets/<id>/?anon_id=     1通
PATCH  sheets/<id>/              直す {anon_id, fields?, severity?, person_name?, include_suicidal?,
                                       include_activity?, hidden_quotes?, included_interpretations?}
DELETE sheets/<id>/              捨てる {anon_id}
POST   sheets/<id>/stamp/        本人が確認した印に、クマが手形を押す {anon_id}
POST   sheets/<id>/pdf/          PDF(手形を押したものだけ) {anon_id}
"""
import json

from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from desk.services import get_or_create_guest, valid_anon_id

from . import info_sheet, sheet_pdf
from .crisis import CRISIS_MESSAGE, CRISIS_RESOURCES
from .models import InformationSheet, Users


def _error(message, status):
    return JsonResponse({"error": message}, status=status)


def _read(request):
    """(body, anon_id, エラー応答)"""
    if request.method == "GET":
        body = {}
        anon_id = request.GET.get("anon_id")
    else:
        try:
            body = json.loads(request.body or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None, None, _error("invalid json", 400)
        if not isinstance(body, dict):
            return None, None, _error("invalid json", 400)
        anon_id = body.get("anon_id")
    if not isinstance(anon_id, str) or not valid_anon_id(anon_id):
        return None, None, _error("anon_id is required", 400)
    return body, anon_id, None


def _own_sheets(anon_id):
    # period_to が無いのは、本人の確認画面ができる前の古い下書き(困り度をAIが付けている)なので出さない
    return InformationSheet.objects.filter(
        user_id__in=Users.objects.filter(anon_id=anon_id), period_to__isnull=False
    ).order_by("-created_at", "-sheet_id")


def _own_sheet(request, sheet_id):
    """(body, sheet, エラー応答)"""
    body, anon_id, error = _read(request)
    if error:
        return None, None, error
    sheet = _own_sheets(anon_id).filter(pk=sheet_id).first()
    if sheet is None:
        return None, None, _error("情報提供書が見つかりません。", 404)
    return body, sheet, None


def sheet_to_dict(sheet):
    data = {
        "id": sheet.pk,
        "status": sheet.status,
        "person_name": sheet.person_name,
        "severity": sheet.severity,
        "fields": [
            {
                "name": name,
                "label": label,
                "text": getattr(sheet, name),
                "quotes": sheet.quotes.get(name, []),
            }
            for name, label, _hint in info_sheet.FIELDS
        ],
        "interpretations": sheet.interpretations,
        "activity": sheet.activity,
        "include_activity": sheet.include_activity,
        "include_suicidal": sheet.include_suicidal,
        "made_by": sheet.made_by,
        "truncated": sheet.truncated,
        "period_from": sheet.period_from.isoformat() if sheet.period_from else None,
        "period_to": sheet.period_to.isoformat() if sheet.period_to else None,
        "created_at": sheet.created_at.isoformat(),
        "stamped_at": sheet.stamped_at.isoformat() if sheet.stamped_at else None,
        "crisis": sheet.crisis,
    }
    if sheet.crisis:
        data.update({"crisis_message": CRISIS_MESSAGE, "resources": CRISIS_RESOURCES})
    return data


@csrf_exempt
@require_http_methods(["GET", "POST"])
def sheets(request):
    body, anon_id, error = _read(request)
    if error:
        return error
    if request.method == "GET":
        return JsonResponse({"sheets": [sheet_to_dict(s) for s in _own_sheets(anon_id)]})

    days = body.get("days", info_sheet.DEFAULT_DAYS)
    if type(days) is not int or not 1 <= days <= info_sheet.MAX_DAYS:
        return _error(f"days は 1〜{info_sheet.MAX_DAYS} で指定してください。", 400)
    try:
        sheet = info_sheet.create_draft(get_or_create_guest(anon_id), days)
    except info_sheet.NoLogsError:
        return _error("この期間には、まだマスターとの会話がありません。カウンターで少し話してから来てください。", 400)
    return JsonResponse(sheet_to_dict(sheet), status=201)


def _is_id_list(value):
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _apply_edit(sheet, body):
    """本人の直しを反映する。おかしな値があれば、理由の文を返す。"""
    fields = body.get("fields", {})
    if not isinstance(fields, dict):
        return "fields の形が正しくありません。"
    for name, text in fields.items():
        if name not in info_sheet.FIELD_NAMES or not isinstance(text, str):
            return "fields の形が正しくありません。"
        if len(text) > info_sheet.MAX_TEXT:
            return f"「{info_sheet.FIELD_LABELS[name]}」は{info_sheet.MAX_TEXT}文字までです。"
        setattr(sheet, name, text.strip())

    if "severity" in body:
        severity = body["severity"]
        if severity is not None and (type(severity) is not int or not 1 <= severity <= 5):
            return "困り度は1〜5で選んでください。"
        sheet.severity = severity
    if "person_name" in body:
        name = body["person_name"]
        if not isinstance(name, str) or len(name.strip()) > 40:
            return "名前は40文字までです。"
        sheet.person_name = name.strip()
    if "include_suicidal" in body:
        if body["include_suicidal"] not in (True, False, None):
            return "include_suicidal は true / false / null です。"
        sheet.include_suicidal = body["include_suicidal"]
    if "include_activity" in body:
        if not isinstance(body["include_activity"], bool):
            return "include_activity は true / false です。"
        sheet.include_activity = body["include_activity"]
    if "hidden_quotes" in body:
        if not _is_id_list(body["hidden_quotes"]):
            return "hidden_quotes の形が正しくありません。"
        for quotes in sheet.quotes.values():
            for quote in quotes:
                quote["hidden"] = quote["id"] in body["hidden_quotes"]
    if "included_interpretations" in body:
        if not _is_id_list(body["included_interpretations"]):
            return "included_interpretations の形が正しくありません。"
        for item in sheet.interpretations:
            item["include"] = item["id"] in body["included_interpretations"]
    return None


@csrf_exempt
@require_http_methods(["GET", "PATCH", "DELETE"])
def sheet_detail(request, sheet_id):
    body, sheet, error = _own_sheet(request, sheet_id)
    if error:
        return error
    if request.method == "DELETE":
        sheet.delete()
        return JsonResponse({"deleted": True})
    if request.method == "PATCH":
        reason = _apply_edit(sheet, body)
        if reason:
            return _error(reason, 400)
        # 手形は「この内容を本人が確認した」印なので、直したら押し直してもらう
        sheet.status = InformationSheet.STATUS_DRAFT
        sheet.stamped_at = None
        sheet.save()
    return JsonResponse(sheet_to_dict(sheet))


@csrf_exempt
@require_http_methods(["POST"])
def sheet_stamp(request, sheet_id):
    _body, sheet, error = _own_sheet(request, sheet_id)
    if error:
        return error
    if getattr(sheet, info_sheet.SUICIDAL) and sheet.include_suicidal is None:
        return _error("「死にたい・消えたい気持ち」を先生に伝えるかどうかを選んでください。", 409)
    if not sheet_pdf.has_content(sheet):
        return _error("まだ何も書かれていません。ひとことでも書いてから手形を押してください。", 409)
    if sheet.status != InformationSheet.STATUS_STAMPED:
        sheet.status = InformationSheet.STATUS_STAMPED
        sheet.stamped_at = timezone.now()
        sheet.save()
    return JsonResponse(sheet_to_dict(sheet))


@csrf_exempt
@require_http_methods(["POST"])
def sheet_pdf_download(request, sheet_id):
    _body, sheet, error = _own_sheet(request, sheet_id)
    if error:
        return error
    if sheet.status != InformationSheet.STATUS_STAMPED:
        return _error("内容を確認して、手形を押してからPDFにできます。", 409)
    response = HttpResponse(sheet_pdf.render(sheet), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="kuma-info-sheet-{sheet.pk}.pdf"'
    response["Cache-Control"] = "no-store"
    return response
