import json
from decimal import Decimal

import tablib
from core.models import Book
from core.tests.resources import BookResource, BookResourceWithStoreInstance
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.test import TestCase

from import_export import results
from import_export.results import Error, InvalidRow, Result, RowResult


class DictSerializationTest(TestCase):
    def test_row_result_to_dict_basic(self):
        row_result = RowResult()
        row_result.import_type = RowResult.IMPORT_TYPE_NEW
        row_result.object_id = 1
        row_result.object_repr = "Test Book"
        row_result.row_values = {"name": "Test Book", "author": "Test Author"}

        data = row_result.to_dict()

        self.assertEqual(data["import_type"], "new")
        self.assertEqual(data["object_id"], 1)
        self.assertEqual(data["object_repr"], "Test Book")
        self.assertEqual(data["row_values"], {"name": "Test Book", "author": "Test Author"})
        self.assertTrue(data["is_valid"])

    def test_row_result_to_dict_with_errors(self):
        row_result = RowResult()
        row_result.import_type = RowResult.IMPORT_TYPE_ERROR
        try:
            raise ValueError("Test error message")
        except ValueError as e:
            row_result.errors.append(Error(e, row=1, number=1))

        data = row_result.to_dict()

        self.assertEqual(data["import_type"], "error")
        self.assertFalse(data["is_valid"])
        self.assertIn("errors", data)
        self.assertEqual(len(data["errors"]), 1)
        self.assertEqual(data["errors"][0]["message"], "Test error message")
        self.assertIn("Traceback", data["errors"][0]["traceback"])

    def test_row_result_to_dict_with_validation_error(self):
        row_result = RowResult()
        row_result.import_type = RowResult.IMPORT_TYPE_INVALID
        row_result.validation_error = ValidationError(
            {
                "name": ["This field is required"],
                "price": ["Enter a valid number"],
                NON_FIELD_ERRORS: ["Non-field specific error"],
            }
        )

        data = row_result.to_dict()

        self.assertEqual(data["import_type"], "invalid")
        self.assertFalse(data["is_valid"])
        self.assertIn("validation_errors", data)
        self.assertEqual(
            data["validation_errors"]["field_specific"],
            {"name": ["This field is required"], "price": ["Enter a valid number"]},
        )
        self.assertEqual(
            data["validation_errors"]["non_field_specific"],
            ["Non-field specific error"],
        )

    def test_row_result_to_dict_with_diff_changes(self):
        row_result = RowResult()
        row_result.import_type = RowResult.IMPORT_TYPE_UPDATE
        row_result.diff_changes = [
            {"field": "name", "old": "Old Name", "new": "New Name"},
            {"field": "price", "old": "10.00", "new": "15.00"},
        ]

        data = row_result.to_dict()

        self.assertIn("diff_changes", data)
        self.assertEqual(len(data["diff_changes"]), 2)
        self.assertEqual(data["diff_changes"][0]["field"], "name")


class InvalidRowToDictTest(TestCase):
    def test_invalid_row_to_dict(self):
        validation_error = ValidationError(
            {
                "name": ["This field is required"],
                NON_FIELD_ERRORS: ["Non-field error"],
            }
        )
        invalid_row = InvalidRow(
            number=5,
            validation_error=validation_error,
            values=("Test", "10.00"),
        )

        data = invalid_row.to_dict()

        self.assertEqual(data["row_number"], 5)
        self.assertEqual(data["error_count"], 2)
        self.assertEqual(
            data["field_specific_errors"],
            {"name": ["This field is required"]},
        )
        self.assertEqual(
            data["non_field_specific_errors"],
            ["Non-field error"],
        )


class ErrorRowToDictTest(TestCase):
    def test_error_row_to_dict(self):
        try:
            raise ValueError("Test error")
        except ValueError as e:
            error = Error(e, row=1, number=3)

        error_row = results.ErrorRow(number=3, errors=[error])

        data = error_row.to_dict()

        self.assertEqual(data["row_number"], 3)
        self.assertEqual(len(data["errors"]), 1)
        self.assertEqual(data["errors"][0]["message"], "Test error")


class ResultToDictTest(TestCase):
    def setUp(self):
        self.result = Result()

    def test_result_to_dict_empty(self):
        data = self.result.to_dict()

        self.assertEqual(
            data["totals"],
            {
                "new": 0,
                "update": 0,
                "delete": 0,
                "skip": 0,
                "error": 0,
                "invalid": 0,
            },
        )
        self.assertEqual(data["total_rows"], 0)
        self.assertFalse(data["has_errors"])
        self.assertFalse(data["has_validation_errors"])
        self.assertEqual(data["base_errors"], [])
        self.assertEqual(data["rows"], [])
        self.assertEqual(data["invalid_rows"], [])
        self.assertEqual(data["error_rows"], [])

    def test_result_to_dict_with_rows(self):
        row1 = RowResult()
        row1.import_type = RowResult.IMPORT_TYPE_NEW
        row1.object_id = 1

        row2 = RowResult()
        row2.import_type = RowResult.IMPORT_TYPE_UPDATE
        row2.object_id = 2

        self.result.append_row_result(row1)
        self.result.append_row_result(row2)
        self.result.increment_row_result_total(row1)
        self.result.increment_row_result_total(row2)
        self.result.total_rows = 2

        data = self.result.to_dict()

        self.assertEqual(data["totals"]["new"], 1)
        self.assertEqual(data["totals"]["update"], 1)
        self.assertEqual(data["total_rows"], 2)
        self.assertEqual(len(data["rows"]), 2)
        self.assertEqual(data["rows"][0]["import_type"], "new")
        self.assertEqual(data["rows"][1]["import_type"], "update")

    def test_result_to_dict_with_validation_errors(self):
        self.result.diff_headers = ["name", "price"]
        validation_error = ValidationError({"name": ["Required"]})
        self.result.append_invalid_row(
            number=2,
            row={"name": "", "price": "10"},
            validation_error=validation_error,
        )

        data = self.result.to_dict()

        self.assertTrue(data["has_validation_errors"])
        self.assertEqual(len(data["invalid_rows"]), 1)
        self.assertEqual(data["invalid_rows"][0]["row_number"], 2)

    def test_result_to_dict_with_base_errors(self):
        try:
            raise Exception("Base error occurred")
        except Exception as e:
            self.result.append_base_error(Error(e))

        data = self.result.to_dict()

        self.assertTrue(data["has_errors"])
        self.assertEqual(len(data["base_errors"]), 1)
        self.assertEqual(data["base_errors"][0]["message"], "Base error occurred")


class FullImportResultTest(TestCase):
    def setUp(self):
        self.resource = BookResource()
        self.book = Book.objects.create(name="Existing Book", price=Decimal("10.00"))

    def test_import_new_book_machine_readable_result(self):
        Book.objects.all().delete()
        dataset = tablib.Dataset(headers=["id", "name", "author_email", "price"])
        dataset.append(["", "New Book", "test@example.com", "25.50"])

        result = self.resource.import_data(dataset, dry_run=True, raise_errors=True)

        data = result.to_dict()

        self.assertEqual(data["total_rows"], 1)
        self.assertEqual(data["totals"]["new"], 1)
        self.assertFalse(data["has_errors"])
        self.assertFalse(data["has_validation_errors"])

        self.assertEqual(len(data["rows"]), 1)
        row_data = data["rows"][0]
        self.assertEqual(row_data["import_type"], "new")
        self.assertTrue(row_data["is_valid"])
        self.assertIn("diff_changes", row_data)

        new_fields = {c["field"] for c in row_data["diff_changes"]}
        self.assertIn("name", new_fields)
        self.assertIn("price", new_fields)

    def test_import_update_book_machine_readable_result(self):
        dataset = tablib.Dataset(headers=["id", "name", "author_email", "price"])
        dataset.append([self.book.pk, "Updated Book", "updated@example.com", "30.00"])

        result = self.resource.import_data(dataset, dry_run=True, raise_errors=True)

        data = result.to_dict()

        self.assertEqual(data["total_rows"], 1)
        self.assertEqual(data["totals"]["update"], 1)

        row_data = data["rows"][0]
        self.assertEqual(row_data["import_type"], "update")
        self.assertIn("diff_changes", row_data)

        changes = row_data["diff_changes"]
        name_change = next((c for c in changes if c["field"] == "name"), None)
        self.assertIsNotNone(name_change)
        self.assertEqual(name_change["old"], "Existing Book")
        self.assertEqual(name_change["new"], "Updated Book")

        price_change = next((c for c in changes if c["field"] == "price"), None)
        self.assertIsNotNone(price_change)
        self.assertEqual(Decimal(str(price_change["old"])), Decimal("10.00"))
        self.assertEqual(Decimal(str(price_change["new"])), Decimal("30.00"))

    def test_import_with_validation_error_machine_readable_result(self):
        class InvalidBookResource(BookResource):
            def validate_instance(self, instance, import_validation_errors=None):
                raise ValidationError(
                    {
                        "name": ["Name cannot contain numbers"],
                        "price": ["Price is too high"],
                    }
                )

        resource = InvalidBookResource()
        dataset = tablib.Dataset(headers=["id", "name", "author_email", "price"])
        dataset.append(["", "Book123", "test@example.com", "1000.00"])

        result = resource.import_data(dataset, dry_run=True, raise_errors=False)

        data = result.to_dict()

        self.assertEqual(data["total_rows"], 1)
        self.assertEqual(data["totals"]["invalid"], 1)
        self.assertTrue(data["has_validation_errors"])

        self.assertEqual(len(data["invalid_rows"]), 1)
        invalid_row = data["invalid_rows"][0]
        self.assertEqual(invalid_row["row_number"], 1)
        self.assertIn("name", invalid_row["field_specific_errors"])
        self.assertIn("price", invalid_row["field_specific_errors"])

    def test_import_with_generic_error_machine_readable_result(self):
        class ErrorBookResource(BookResource):
            def save_instance(self, instance, is_create, row, **kwargs):
                raise Exception("Database connection failed")

        resource = ErrorBookResource()
        dataset = tablib.Dataset(headers=["id", "name", "author_email", "price"])
        dataset.append(["", "New Book", "test@example.com", "25.50"])

        result = resource.import_data(dataset, dry_run=True, raise_errors=False)

        data = result.to_dict()

        self.assertEqual(data["total_rows"], 1)
        self.assertEqual(data["totals"]["error"], 1)
        self.assertTrue(data["has_errors"])

        self.assertEqual(len(data["error_rows"]), 1)
        error_row = data["error_rows"][0]
        self.assertEqual(error_row["row_number"], 1)
        self.assertIn("Database connection failed", error_row["errors"][0]["message"])

    def test_mixed_import_types_machine_readable_result(self):
        book1 = Book.objects.create(name="Book1", price=Decimal("10.00"))
        Book.objects.create(name="Book2", price=Decimal("20.00"))

        dataset = tablib.Dataset(headers=["id", "name", "author_email", "price"])
        dataset.append([book1.pk, "Updated Book1", "update@example.com", "15.00"])
        dataset.append(["", "New Book3", "new@example.com", "30.00"])

        result = self.resource.import_data(dataset, dry_run=True, raise_errors=True)

        data = result.to_dict()

        self.assertEqual(data["total_rows"], 2)
        self.assertEqual(data["totals"]["new"], 1)
        self.assertEqual(data["totals"]["update"], 1)

        self.assertEqual(len(data["rows"]), 2)

    def test_json_serializable(self):
        Book.objects.all().delete()
        dataset = tablib.Dataset(headers=["id", "name", "author_email", "price"])
        dataset.append(["", "Test Book", "test@example.com", "25.50"])

        result = self.resource.import_data(dataset, dry_run=True, raise_errors=True)
        data = result.to_dict()

        json_str = json.dumps(data, default=str)
        parsed = json.loads(json_str)

        self.assertEqual(parsed["total_rows"], 1)
        self.assertEqual(parsed["totals"]["new"], 1)
