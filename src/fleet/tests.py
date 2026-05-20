from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from .models import Car, Driver, TaxiOrder


class IndexPageTests(TestCase):
    def test_home_page_is_available(self):
        response = self.client.get(reverse("index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Заказы таксопарка")

    def test_home_page_displays_saved_data(self):
        car = Car.objects.create(
            brand="Toyota Camry",
            car_class=Car.CarClass.BUSINESS,
            license_plate="А123АА777",
            color="Черный",
            production_year=2021,
        )
        driver = Driver.objects.create(
            last_name="Иванов",
            first_name="Иван",
            middle_name="Иванович",
            birth_date="1988-05-10",
            inn="123456789012",
            passport_series="1234",
            passport_number="567890",
            car=car,
        )
        TaxiOrder.objects.create(
            order_date="2026-04-15",
            order_time="14:30",
            pickup_address="г. Москва, ул. Ленина, 10",
            destination_address="г. Москва, ул. Тверская, 5",
            passenger_count=3,
            estimated_route_length=Decimal("12.5"),
            driver=driver,
        )

        response = self.client.get(reverse("index"))

        self.assertContains(response, "Toyota Camry")
        self.assertContains(response, "Иванов Иван Иванович")
        self.assertContains(response, "г. Москва, ул. Ленина, 10")
