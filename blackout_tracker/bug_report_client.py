"""Asynchronous HTTPS submission; no credentials are shipped in the desktop app."""
import json
import re
from PySide6.QtCore import QObject, Signal, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

ENDPOINT = 'https://europe-west1-portfolio-8227c.cloudfunctions.net/submitBlackoutBugReport'
MAX_BYTES = 128 * 1024


def validate_report(report):
    description = report['description']
    if not description or len(description) > 10000:
        return 'Опишіть проблему: від 1 до 10 000 символів.'
    email = report['email']
    if email and (len(email) > 254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email)):
        return 'Перевірте адресу електронної пошти або залиште поле порожнім.'
    if len(json.dumps(report, ensure_ascii=False).encode('utf-8')) > MAX_BYTES:
        return 'Звіт завеликий. Скоротіть опис або приберіть діагностику.'
    return None


class BugReportClient(QObject):
    completed = Signal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.reply = None

    def send(self, report):
        if self.reply is not None:
            return
        self.report_id = report['report_id']
        request = QNetworkRequest(QUrl(ENDPOINT))
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, 'application/json')
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(30000)
        self.reply = self.network.post(request, json.dumps(report, ensure_ascii=False).encode('utf-8'))
        self.reply.finished.connect(self.finished)

    def finished(self):
        reply, self.reply = self.reply, None
        success = False
        message = 'Не вдалося надіслати звіт. Перевірте з’єднання та спробуйте ще раз. Введені дані збережено у формі.'
        try:
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if status == 429:
                message = 'Забагато звернень. Спробуйте надіслати звіт через годину.'
            elif status == 409:
                message = 'Попередню версію цього звіту вже отримано. Змініть опис, щоб надіслати новий звіт.'
            if status in (200, 201) and reply.error() == QNetworkReply.NetworkError.NoError:
                data = json.loads(bytes(reply.readAll()))
                success = data.get('report_id') == self.report_id and data.get('ok') is True
        except (ValueError, TypeError, AttributeError):
            pass
        finally:
            reply.deleteLater()
        self.completed.emit(success, self.report_id if success else message)
