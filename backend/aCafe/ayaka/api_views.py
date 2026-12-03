"""
彩花のアトリエのAPI(Next.js の /atelier から使う)。

本人確認は desk と同じく anon_id(ブラウザの localStorage に入っている匿名ID)で行う。
  GET  gallery/?anon_id=...        展示室(誰でも見られる)
  GET  storage/?anon_id=...        収蔵庫(本人の作品だけ)
  GET  tank/                       ゴミ箱タンクの溜まり具合
  GET  sculptures/<id>/?anon_id=   1作品(収蔵庫の作品は本人にしか見えない)
  POST sculptures/<id>/            名前・別名の変更、展示⇔収蔵庫の移動(本人だけ)
  POST sculptures/<id>/break/      壊す(本人だけ)
  POST listen/                     今すぐ話を聴いて作ってもらう(本人の新しい発言から)

既存の views.py は sosuke.views に無い関数を import しているため、こちらは別ファイルにしている。
"""
import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from sosuke.models import Users

from . import sculpture as atelier
from .models import Sculpture

GALLERY_LIMIT = 120


# ---------------------------------------------------------------------
# 共通
# ---------------------------------------------------------------------
def _viewer_from_anon_id(anon_id):
    """anon_id から閲覧者を探す。いなければ None(作らない。見るだけの人もいるため)。"""
    if not anon_id:
        return None
    return Users.objects.filter(anon_id=anon_id).first()


def _read_body(request):
    try:
        return json.loads(request.body or "{}"), None
    except json.JSONDecodeError:
        return None, JsonResponse({"error": "invalid json"}, status=400)


def sculpture_to_dict(s, viewer=None):
    """
    公開してよい情報だけを返す。持ち主・元の会話の種類・別名・制作メモは本人にだけ見せる。
    (欠片から生まれた作品は誰のものでもないので、制作メモも公開する)
    """
    is_mine = viewer is not None and s.owner_id == viewer.pk
    data = {
        "id": s.pk,
        "title": s.title,
        "params": s.params,
        "seed": s.seed,
        "is_fused": s.is_fused,
        "fragment_count": s.fragment_count,
        "created_at": s.created_at.isoformat(),
        "is_mine": is_mine,
    }
    if s.is_fused:
        data["note"] = s.note
    if is_mine:
        data.update(
            {
                "status": s.status,
                "source": s.source,
                "alias": s.alias,
                "ayaka_title": s.ayaka_title,
                "note": s.note,
            }
        )
    return data


def _get_visible(sculpture_id, viewer):
    s = Sculpture.objects.filter(pk=sculpture_id).first()
    if s is None:
        return None
    if s.status == Sculpture.STATUS_STORED and (viewer is None or s.owner_id != viewer.pk):
        return None  # 他人の収蔵庫は「無い」ことにする
    return s


# ---------------------------------------------------------------------
# 見る
# ---------------------------------------------------------------------
@require_http_methods(["GET"])
def gallery(request):
    viewer = _viewer_from_anon_id(request.GET.get("anon_id"))
    qs = Sculpture.objects.filter(status=Sculpture.STATUS_DISPLAYED)[:GALLERY_LIMIT]
    return JsonResponse(
        {"sculptures": [sculpture_to_dict(s, viewer) for s in qs], "tank": atelier.tank_state()}
    )


@require_http_methods(["GET"])
def storage(request):
    viewer = _viewer_from_anon_id(request.GET.get("anon_id"))
    if viewer is None:
        return JsonResponse({"sculptures": []})
    qs = Sculpture.objects.filter(owner=viewer, status=Sculpture.STATUS_STORED)
    return JsonResponse({"sculptures": [sculpture_to_dict(s, viewer) for s in qs]})


@require_http_methods(["GET"])
def tank(request):
    return JsonResponse(atelier.tank_state())


# ---------------------------------------------------------------------
# 1作品
# ---------------------------------------------------------------------
@csrf_exempt
@require_http_methods(["GET", "POST"])
def sculpture_detail(request, sculpture_id):
    if request.method == "GET":
        viewer = _viewer_from_anon_id(request.GET.get("anon_id"))
        s = _get_visible(sculpture_id, viewer)
        if s is None:
            return JsonResponse({"error": "not found"}, status=404)
        return JsonResponse(sculpture_to_dict(s, viewer))

    body, error = _read_body(request)
    if error:
        return error
    viewer = _viewer_from_anon_id(body.get("anon_id"))
    s = _get_visible(sculpture_id, viewer)
    if s is None:
        return JsonResponse({"error": "not found"}, status=404)
    if viewer is None or s.owner_id != viewer.pk:
        return JsonResponse({"error": "only the owner can change this"}, status=403)

    if "title" in body:
        title = str(body.get("title") or "").strip()
        if len(title) > atelier.TITLE_MAX:
            return JsonResponse({"error": f"title must be {atelier.TITLE_MAX} characters or less"}, status=400)
        s.title = title or s.ayaka_title  # 空にしたら彩花の原題に戻す
    if "alias" in body:
        alias = str(body.get("alias") or "").strip()
        if len(alias) > atelier.TITLE_MAX:
            return JsonResponse({"error": f"alias must be {atelier.TITLE_MAX} characters or less"}, status=400)
        s.alias = alias
    if "status" in body:
        if body["status"] not in (Sculpture.STATUS_DISPLAYED, Sculpture.STATUS_STORED):
            return JsonResponse({"error": "status must be displayed or stored"}, status=400)
        s.status = body["status"]
    s.save()
    return JsonResponse(sculpture_to_dict(s, viewer))


@csrf_exempt
@require_http_methods(["POST"])
def break_sculpture(request, sculpture_id):
    body, error = _read_body(request)
    if error:
        return error
    viewer = _viewer_from_anon_id(body.get("anon_id"))
    s = _get_visible(sculpture_id, viewer)
    if s is None:
        return JsonResponse({"error": "not found"}, status=404)
    if s.is_fused:
        return JsonResponse({"error": "this one belongs to no one"}, status=403)
    if viewer is None or s.owner_id != viewer.pk:
        return JsonResponse({"error": "only the owner can break this"}, status=403)

    keep_fragment = bool(body.get("keep_fragment", True))
    fusing = atelier.break_sculpture(s, keep_fragment=keep_fragment)
    return JsonResponse({"broken": True, "kept_fragment": keep_fragment, "fusing": fusing, "tank": atelier.tank_state()})


# ---------------------------------------------------------------------
# 今すぐ聴いてもらう
# ---------------------------------------------------------------------
@csrf_exempt
@require_http_methods(["POST"])
def listen(request):
    body, error = _read_body(request)
    if error:
        return error
    viewer = _viewer_from_anon_id(body.get("anon_id"))
    if viewer is None:
        return JsonResponse({"error": "unknown user"}, status=404)

    sources = [body["source"]] if body.get("source") else [Sculpture.SOURCE_SOSUKE, Sculpture.SOURCE_DESK]
    if any(src not in (Sculpture.SOURCE_SOSUKE, Sculpture.SOURCE_DESK) for src in sources):
        return JsonResponse({"error": "source must be sosuke or desk"}, status=400)

    # 発言が多いほうから聴く
    sources.sort(key=lambda src: atelier.count_new_messages(viewer, src), reverse=True)
    for src in sources:
        if atelier.count_new_messages(viewer, src) < atelier.MANUAL_MIN_MESSAGES:
            continue
        try:
            s = atelier.listen_and_craft(
                viewer, src, min_messages=atelier.MANUAL_MIN_MESSAGES, raise_errors=True
            )
        except atelier.CraftError as e:
            return JsonResponse({"error": "ayaka could not make anything this time", "reason": str(e)}, status=502)
        if s is None:
            return JsonResponse({"error": "not enough new words yet", "needed": atelier.MANUAL_MIN_MESSAGES}, status=409)
        return JsonResponse(sculpture_to_dict(s, viewer), status=201)
    return JsonResponse({"error": "not enough new words yet", "needed": atelier.MANUAL_MIN_MESSAGES}, status=409)
