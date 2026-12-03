from django.contrib import admin

from dashboard.models import StoreRole


@admin.register(StoreRole)
class StoreRoleAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "store")
    list_filter = ("role", "store")
    search_fields = ("user__username", "store__slug")
