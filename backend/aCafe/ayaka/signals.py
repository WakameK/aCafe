"""
彩花が「なんとなく聴いている」仕組み。

マスターとの会話(sosuke.ChatLog)と、誰かと話す(desk.Message)に本人の発言が保存されるたびに、
しおり以降の発言数を数え、溜まっていたら裏で作品を作り始める。
deskやsosukeのコードには手を入れず、保存の通知(post_save)だけを受け取る。

ATELIER_AUTO_LISTEN=false にすると自動で聴くのを止められる(手動の /api/atelier/listen/ は使える)。
"""
import os

from django.db.models.signals import post_save
from django.dispatch import receiver

from desk.models import Message
from sosuke.models import ChatLog

from . import sculpture as atelier
from .models import Sculpture


def auto_listen_enabled():
    return os.environ.get("ATELIER_AUTO_LISTEN", "true").lower() not in ("0", "false", "no")


@receiver(post_save, sender=ChatLog, dispatch_uid="ayaka_listen_sosuke")
def listen_sosuke(sender, instance, created, **kwargs):
    if not created or instance.role != "user" or not auto_listen_enabled():
        return
    atelier.maybe_listen(instance.user, Sculpture.SOURCE_SOSUKE)


@receiver(post_save, sender=Message, dispatch_uid="ayaka_listen_desk")
def listen_desk(sender, instance, created, **kwargs):
    if not created or instance.sender_type != Message.SENDER_HUMAN or instance.user_id is None:
        return
    if not auto_listen_enabled():
        return
    atelier.maybe_listen(instance.user, Sculpture.SOURCE_DESK)
