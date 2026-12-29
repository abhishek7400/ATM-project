from django.urls import path
from bank import views as v
urlpatterns = [
    path("", v.index, name="index"), path("register/", v.register, name="register"),
    path("login/", v.login_view, name="login"), path("admin/login/", v.login_view, {"staff": True}, name="admin_login"),
    path("logout/", v.logout_view, name="logout"), path("dashboard/", v.dashboard, name="dashboard"),
    path("balance/", v.balance, name="balance"), path("api/balance/", v.api_balance),
    *[path(f"{k}/", v.operation, {"kind": k}, name=k) for k in ("withdraw", "deposit", "transfer")],
    path("statement/", v.statement, name="statement"), path("receipt/<int:tid>/", v.receipt, name="receipt"),
    path("change-pin/", v.change_pin, name="change_pin"), path("admin/", v.admin_dashboard, name="admin"),
    path("admin/create/", v.admin_create, name="create"), path("admin/manage/<int:uid>/", v.manage, name="manage"),
]
