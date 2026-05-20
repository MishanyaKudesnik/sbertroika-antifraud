from django.contrib import admin

from .models import Car, Driver, TaxiOrder

admin.site.site_header = "Администрирование таксопарка"
admin.site.site_title = "Таксопарк"
admin.site.index_title = "Управление объектами приложения"


@admin.register(Car)
class CarAdmin(admin.ModelAdmin):
    list_display = ("brand", "car_class", "license_plate", "color", "production_year")
    list_filter = ("car_class", "color", "production_year")
    search_fields = ("brand", "license_plate", "color")
    ordering = ("brand", "license_plate")


@admin.register(Driver)
class DriverAdmin(admin.ModelAdmin):
    list_display = (
        "last_name",
        "first_name",
        "middle_name",
        "birth_date",
        "inn",
        "passport_data",
        "car",
    )
    list_filter = ("birth_date", "car__car_class")
    search_fields = (
        "last_name",
        "first_name",
        "middle_name",
        "inn",
        "passport_series",
        "passport_number",
        "car__brand",
        "car__license_plate",
    )
    autocomplete_fields = ("car",)

    @admin.display(description="Паспорт")
    def passport_data(self, obj):
        return f"{obj.passport_series} {obj.passport_number}"


@admin.register(TaxiOrder)
class TaxiOrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_date",
        "order_time",
        "pickup_address",
        "destination_address",
        "passenger_count",
        "estimated_route_length",
        "driver",
    )
    list_filter = ("order_date", "passenger_count", "driver__car__car_class")
    search_fields = (
        "pickup_address",
        "destination_address",
        "driver__last_name",
        "driver__first_name",
        "driver__car__license_plate",
    )
    autocomplete_fields = ("driver",)
    date_hierarchy = "order_date"
