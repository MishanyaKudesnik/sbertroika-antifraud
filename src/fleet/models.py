from datetime import date
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models


class Car(models.Model):
    class CarClass(models.TextChoices):
        BUSINESS = "business", "Бизнес"
        ECONOMY = "economy", "Эконом"

    brand = models.CharField("Марка", max_length=100)
    car_class = models.CharField("Класс", max_length=20, choices=CarClass.choices)
    license_plate = models.CharField("Госномер автомобиля", max_length=20, unique=True)
    color = models.CharField("Цвет", max_length=50)
    production_year = models.PositiveIntegerField(
        "Год выпуска",
        validators=[
            MinValueValidator(1900),
            MaxValueValidator(date.today().year),
        ],
    )

    class Meta:
        verbose_name = "Автомобиль"
        verbose_name_plural = "Автомобили"
        ordering = ["brand", "license_plate"]

    def __str__(self):
        return f"{self.brand} ({self.license_plate})"


class Driver(models.Model):
    inn_validator = RegexValidator(
        regex=r"^\d{12}$",
        message="ИНН должен состоять из 12 цифр.",
    )
    passport_series_validator = RegexValidator(
        regex=r"^\d{4}$",
        message="Серия паспорта должна состоять из 4 цифр.",
    )
    passport_number_validator = RegexValidator(
        regex=r"^\d{6}$",
        message="Номер паспорта должен состоять из 6 цифр.",
    )

    last_name = models.CharField("Фамилия", max_length=100)
    first_name = models.CharField("Имя", max_length=100)
    middle_name = models.CharField("Отчество", max_length=100)
    birth_date = models.DateField("Дата рождения")
    inn = models.CharField("ИНН", max_length=12, unique=True, validators=[inn_validator])
    passport_series = models.CharField(
        "Серия паспорта",
        max_length=4,
        validators=[passport_series_validator],
    )
    passport_number = models.CharField(
        "Номер паспорта",
        max_length=6,
        validators=[passport_number_validator],
    )
    car = models.ForeignKey(
        Car,
        on_delete=models.PROTECT,
        related_name="drivers",
        verbose_name="Машина",
    )

    class Meta:
        verbose_name = "Водитель"
        verbose_name_plural = "Водители"
        ordering = ["last_name", "first_name", "middle_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["passport_series", "passport_number"],
                name="unique_driver_passport",
            )
        ]

    @property
    def full_name(self):
        return f"{self.last_name} {self.first_name} {self.middle_name}"

    def __str__(self):
        return self.full_name


class TaxiOrder(models.Model):
    order_date = models.DateField("Дата")
    order_time = models.TimeField("Время")
    pickup_address = models.CharField("Адрес подачи такси", max_length=255)
    destination_address = models.CharField(
        "Предположительный адрес следования такси",
        max_length=255,
    )
    passenger_count = models.PositiveSmallIntegerField(
        "Количество пассажиров",
        validators=[MinValueValidator(1), MaxValueValidator(8)],
    )
    estimated_route_length = models.DecimalField(
        "Ориентировочная длина маршрута (км)",
        max_digits=6,
        decimal_places=1,
        validators=[MinValueValidator(Decimal("0.1"))],
    )
    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name="Водитель",
    )

    class Meta:
        verbose_name = "Заказ"
        verbose_name_plural = "Заказы"
        ordering = ["-order_date", "-order_time"]

    def __str__(self):
        return f"Заказ {self.order_date:%d.%m.%Y} {self.order_time:%H:%M}"
