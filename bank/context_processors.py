from .ai import get_ai_status


def ai_status(request):
    return {"ai_engine": get_ai_status()}
