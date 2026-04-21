import json
from decimal import Decimal

import tablib
from core.models import Book
from core.tests.resources import BookResource
from django.core.exceptions import ValidationError
from django.test import TestCase


class DemoBookResource(BookResource):
    def validate_instance(self, instance, import_validation_errors=None):
        if instance.name and "invalid" in instance.name.lower():
            raise ValidationError(
                {
                    "name": ["Name contains 'invalid' which is not allowed"],
                    "price": ["Price validation failed for invalid book"],
                }
            )
        super().validate_instance(instance, import_validation_errors)

    def save_instance(self, instance, is_create, row, **kwargs):
        if instance.name and "error" in instance.name.lower():
            raise Exception("Database connection error: cannot save this book")
        super().save_instance(instance, is_create, row, **kwargs)

    def for_delete(self, row, instance):
        return row.get("name", "").lower().startswith("delete:")

    def skip_row(self, instance, original, row, import_validation_errors=None):
        return row.get("name", "").lower().startswith("skip:")


class ImportSummaryDemoTest(TestCase):
    def test_import_summary_demo(self):
        existing_book1 = Book.objects.create(
            name="Existing Book A",
            author_email="a@example.com",
            price=Decimal("10.00")
        )
        existing_book2 = Book.objects.create(
            name="Existing Book B",
            author_email="b@example.com",
            price=Decimal("20.00")
        )
        existing_book3 = Book.objects.create(
            name="Existing Book C",
            author_email="c@example.com",
            price=Decimal("30.00")
        )

        dataset = tablib.Dataset(headers=["id", "name", "author_email", "price"])
        dataset.append([existing_book1.pk, "Updated Book A", "updated_a@example.com", "15.50"])
        dataset.append(["", "New Book X", "new_x@example.com", "99.99"])
        dataset.append([existing_book2.pk, "delete: Existing Book B", "b@example.com", "20.00"])
        dataset.append([existing_book3.pk, "skip: Don't update C", "skipped@example.com", "999.99"])
        dataset.append(["", "Invalid Book Name", "invalid@example.com", "50.00"])
        dataset.append(["", "Error Book", "error@example.com", "75.00"])
        dataset.append(["", "New Book Y", "new_y@example.com", "125.00"])

        resource = DemoBookResource()
        result = resource.import_data(dataset, dry_run=True, raise_errors=False)
        summary = result.to_dict()

        for row in summary["rows"]:
            if row.get('errors'):
                for e in row['errors']:
                    if 'traceback' in e:
                        e['traceback'] = "(traceback omitted)"
        for err_row in summary["error_rows"]:
            for e in err_row['errors']:
                if 'traceback' in e:
                    e['traceback'] = "(traceback omitted)"

        def default_serializer(obj):
            if isinstance(obj, Decimal):
                return str(obj)
            return str(obj)

        print("\n" + "=" * 80)
        print("=== result.to_dict() 完整结构化输出 (可直接复制使用) ===")
        print("=" * 80 + "\n")

        json_output = json.dumps(summary, indent=2, default=default_serializer, ensure_ascii=False)
        print(json_output)

        print("\n" + "=" * 80)
        print("=== 输出结束 ===")
        print("=" * 80)

        self.assertEqual(summary['total_rows'], 7)
        self.assertEqual(summary['totals']['new'], 2)
        self.assertEqual(summary['totals']['update'], 1)
        self.assertEqual(summary['totals']['delete'], 1)
        self.assertEqual(summary['totals']['skip'], 1)
        self.assertEqual(summary['totals']['error'], 1)
        self.assertEqual(summary['totals']['invalid'], 1)
        self.assertTrue(summary['has_errors'])
        self.assertTrue(summary['has_validation_errors'])
