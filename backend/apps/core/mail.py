from django.core.mail.backends.console import EmailBackend


class ReadableConsoleBackend(EmailBackend):
    """E-postayı terminale düz metin yazar, linkler bölünmeden kopyalanır."""

    def write_message(self, message):
        self.stream.write(
            f"Kime: {', '.join(message.to)}\nKonu: {message.subject}\n\n"
            f"{message.body}\n{'-' * 79}\n"
        )
