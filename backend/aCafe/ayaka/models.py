# =======================================================================
# ayaka'smodels.py
# =======================================================================
from django.db import models

from sosuke.models import Users

# Create your models here.

# =======================================================================
# 彩花が作成した作品のモデル
# =======================================================================
class opus(models.Model):
    opus_id = models.AutoField(primary_key=True)   #自動で1から始まるIDを振る
    title = models.CharField(max_length=100)       #作品のタイトル
    content = models.TextField()                   #作品の内容
    created_at = models.DateTimeField(auto_now_add=True)  #作成日時


# =======================================================================
# 造形物(アトリエに並ぶ3Dのモノ)
# -----------------------------------------------------------------------
# 形そのもの(メッシュ)は保存しない。params と seed だけを持ち、
# フロントの three.js が毎回同じ形を組み立て直す。
# 元になった会話の文章も保存しない(壊したときに本当に何も残らないように)。
# =======================================================================
class Sculpture(models.Model):
    STATUS_DISPLAYED = "displayed"  # 展示室に並んでいる(誰でも見られる)
    STATUS_STORED = "stored"        # 収蔵庫に仕舞ってある(本人だけが見られる)
    STATUS_CHOICES = [
        (STATUS_DISPLAYED, "展示中"),
        (STATUS_STORED, "収蔵庫"),
    ]

    SOURCE_SOSUKE = "sosuke"  # マスター(聡介)との会話から
    SOURCE_DESK = "desk"      # 誰かと話す(desk)での本人の発言から
    SOURCE_FUSED = "fused"    # ゴミ箱タンクの欠片から生まれた
    SOURCE_CHOICES = [
        (SOURCE_SOSUKE, "マスターとの会話"),
        (SOURCE_DESK, "誰かとの会話"),
        (SOURCE_FUSED, "欠片から"),
    ]

    # 元になったユーザー。欠片から生まれた作品は誰のものでもないので null
    owner = models.ForeignKey(
        Users, on_delete=models.CASCADE, null=True, blank=True, related_name="sculptures"
    )
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_DISPLAYED)

    params = models.JSONField()        # 感情の値・色など、形を作るためのパラメータ
    seed = models.PositiveIntegerField()  # 同じ形を作り直すための乱数の種

    ayaka_title = models.CharField(max_length=40)          # 彩花がつけた原題
    title = models.CharField(max_length=40)                # 展示で見える名前(本人が書き換えられる)
    alias = models.CharField(max_length=40, blank=True, default="")  # 本人にだけ見える別名
    note = models.CharField(max_length=200, blank=True, default="")  # 彩花の制作メモ

    fragment_count = models.PositiveIntegerField(default=0)  # 欠片から生まれた作品なら、使った欠片の数

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_fused(self):
        return self.source == self.SOURCE_FUSED

    def __str__(self):
        return self.title


# =======================================================================
# 欠片(ゴミ箱タンクに溜まっていくもの)
# -----------------------------------------------------------------------
# 壊された造形物から残るのは、色と感情ラベルと形の癖だけ。
# 誰のものだったか・何の話だったかは持たない。
# =======================================================================
class Fragment(models.Model):
    emotion = models.CharField(max_length=20)  # 一番強かった感情のラベル(例: sadness)
    color = models.CharField(max_length=7)     # "#rrggbb"
    shape = models.JSONField(default=dict)     # 形の癖(intensity / arousal など、数値だけ)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


# =======================================================================
# 彩花が「どこまで聴いたか」の印
# -----------------------------------------------------------------------
# 同じ会話から何度も作品を作らないためのしおり。時刻だけを持つ。
# 作品を壊してもこれは残す(壊した会話からまた同じモノが生まれないように)。
# =======================================================================
class ListeningMark(models.Model):
    user = models.ForeignKey(Users, on_delete=models.CASCADE, related_name="listening_marks")
    source = models.CharField(max_length=10, choices=Sculpture.SOURCE_CHOICES[:2])
    last_heard_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "source"], name="uniq_listening_mark"),
        ]
