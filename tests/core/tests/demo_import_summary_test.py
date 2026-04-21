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
        print("\n" + "=" * 80)
        print("DEMO: 导入预览机器可读摘要结果")
        print("=" * 80)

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

        print(f"\n数据库中现有 {Book.objects.count()} 本书:")
        for book in Book.objects.all():
            print(f"  - {book.name} (价格: {book.price})")

        dataset = tablib.Dataset(headers=["id", "name", "author_email", "price"])

        dataset.append([existing_book1.pk, "Updated Book A", "updated_a@example.com", "15.50"])

        dataset.append(["", "New Book X", "new_x@example.com", "99.99"])

        dataset.append([existing_book2.pk, "delete: Existing Book B", "b@example.com", "20.00"])

        dataset.append([existing_book3.pk, "skip: Don't update C", "skipped@example.com", "999.99"])

        dataset.append(["", "Invalid Book Name", "invalid@example.com", "50.00"])

        dataset.append(["", "Error Book", "error@example.com", "75.00"])

        dataset.append(["", "New Book Y", "new_y@example.com", "125.00"])

        print("\n" + "=" * 80)
        print("导入的 CSV 数据 (共 7 行):")
        print("=" * 80)
        for i, row in enumerate(dataset.dict, 1):
            print(f"\n行 {i}:")
            print(f"  ID: {row['id'] or '(新增)'}")
            print(f"  名称: {row['name']}")
            print(f"  邮箱: {row['author_email']}")
            print(f"  价格: {row['price']}")

        resource = DemoBookResource()

        print("\n" + "=" * 80)
        print("执行试运行导入 (dry_run=True)...")
        print("=" * 80)

        result = resource.import_data(
            dataset,
            dry_run=True,
            raise_errors=False
        )

        summary = result.to_dict()

        print("\n" + "=" * 80)
        print("机器可读摘要结果 (result.to_dict())")
        print("=" * 80)

        print("\n" + "-" * 80)
        print("1. 总计统计 (totals)")
        print("-" * 80)
        print(f"  总行数: {summary['total_rows']}")
        print(f"  新增 (new): {summary['totals']['new']}")
        print(f"  更新 (update): {summary['totals']['update']}")
        print(f"  删除 (delete): {summary['totals']['delete']}")
        print(f"  跳过 (skip): {summary['totals']['skip']}")
        print(f"  报错 (error): {summary['totals']['error']}")
        print(f"  校验失败 (invalid): {summary['totals']['invalid']}")
        print(f"\n  是否有错误: {summary['has_errors']}")
        print(f"  是否有校验失败: {summary['has_validation_errors']}")

        print("\n" + "-" * 80)
        print("2. 各行详细状态 (rows)")
        print("-" * 80)

        for i, row in enumerate(summary['rows'], 1):
            print(f"\n  行 {i}:")
            print(f"    导入类型: {row['import_type']}")
            print(f"    是否有效: {row['is_valid']}")
            if row.get('object_id'):
                print(f"    对象ID: {row['object_id']}")
            if row.get('object_repr'):
                print(f"    对象表示: {row['object_repr']}")

            if row.get('diff_changes'):
                print(f"\n    字段变更 (diff_changes):")
                for change in row['diff_changes']:
                    old_val = change['old'] if change['old'] is not None else '(无/新增)'
                    new_val = change['new'] if change['new'] is not None else '(无)'
                    print(f"      - {change['field']}: {old_val} -> {new_val}")

        print("\n" + "-" * 80)
        print("3. 校验失败的行 (invalid_rows)")
        print("-" * 80)

        if summary['invalid_rows']:
            for invalid_row in summary['invalid_rows']:
                print(f"\n  行号: {invalid_row['row_number']}")
                print(f"  错误总数: {invalid_row['error_count']}")

                if invalid_row.get('field_specific_errors'):
                    print(f"\n  字段特定错误:")
                    for field, errors in invalid_row['field_specific_errors'].items():
                        print(f"    - {field}: {', '.join(errors)}")

                if invalid_row.get('non_field_specific_errors'):
                    print(f"\n  非字段特定错误:")
                    for error in invalid_row['non_field_specific_errors']:
                        print(f"    - {error}")
        else:
            print("  (无)")

        print("\n" + "-" * 80)
        print("4. 报错的行 (error_rows)")
        print("-" * 80)

        if summary['error_rows']:
            for error_row in summary['error_rows']:
                print(f"\n  行号: {error_row['row_number']}")
                print(f"  错误详情:")
                for error in error_row['errors']:
                    print(f"    - 消息: {error['message']}")
                    if error.get('traceback'):
                        print(f"    - 堆栈追踪: (已省略，可通过 traceback 字段获取)")
        else:
            print("  (无)")

        print("\n" + "=" * 80)
        print("JSON 格式输出 (可直接用于自动化处理)")
        print("=" * 80)

        def default_serializer(obj):
            if isinstance(obj, Decimal):
                return str(obj)
            return str(obj)

        json_output = json.dumps(summary, indent=2, default=default_serializer, ensure_ascii=False)
        print(json_output)

        self.assertEqual(summary['total_rows'], 7)
        self.assertEqual(summary['totals']['new'], 2)
        self.assertEqual(summary['totals']['update'], 1)
        self.assertEqual(summary['totals']['delete'], 1)
        self.assertEqual(summary['totals']['skip'], 1)
        self.assertEqual(summary['totals']['error'], 1)
        self.assertEqual(summary['totals']['invalid'], 1)
        self.assertTrue(summary['has_errors'])
        self.assertTrue(summary['has_validation_errors'])

        print("\n" + "=" * 80)
        print("验证完成! 所有断言通过")
        print("=" * 80)
