from django.apps import AppConfig


class AyakaConfig(AppConfig):
    name = 'ayaka'

    def ready(self):
        # 会話が保存されたら彩花が「なんとなく聴く」ためのシグナルを登録する
        from . import signals  # noqa: F401
