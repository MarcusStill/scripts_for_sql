import argparse
import os
import sys
from pathlib import Path

UTF8_BOM = b"\xef\xbb\xbf"


def remove_bom_from_file(file_path: Path) -> bool:
    """Удаляет UTF-8 BOM из файла. Возвращает True, если BOM был найден и удален."""
    try:
        # Быстрая проверка первых 3 байт
        with open(file_path, "rb") as f:
            header = f.read(3)

        if header == UTF8_BOM:
            # Читаем все содержимое после BOM
            with open(file_path, "rb") as f:
                f.seek(3)
                content = f.read()

            # Перезаписываем файл без BOM
            with open(file_path, "wb") as f:
                f.write(content)

            return True

    except (PermissionError, OSError) as err:
        print(f"[ОШИБКА ДОСТУПА] {file_path}: {err}", file=sys.stderr)

    return False


def process_directory(target_dir: Path, dry_run: bool = False):
    total_scanned = 0
    total_cleaned = 0

    print(f"Сканирование каталога: {target_dir.resolve()}\n")

    for root, _, files in os.walk(target_dir):
        for file_name in files:
            file_path = Path(root) / file_name

            # Пропускаем симлинки во избежание циклов и перезаписи внешних файлов
            if file_path.is_symlink():
                continue

            total_scanned += 1

            if dry_run:
                try:
                    with open(file_path, "rb") as f:
                        if f.read(3) == UTF8_BOM:
                            print(f"[BOM НАЙДЕН] {file_path}")
                            total_cleaned += 1
                except (PermissionError, OSError):
                    pass
            else:
                if remove_bom_from_file(file_path):
                    print(f"[BOM УДАЛЕН] {file_path}")
                    total_cleaned += 1

    print("\n--- Итоги ---")
    print(f"Всего файлов проверено: {total_scanned}")
    action_word = "найдено" if dry_run else "очищено"
    print(f"Файлов с BOM {action_word}: {total_cleaned}")


def main():
    parser = argparse.ArgumentParser(
        description="Рекурсивное удаление UTF-8 BOM из файлов в каталоге."
    )
    parser.add_argument(
        "directory",
        nargs="?",
        default=".",
        help="Путь к целевой директории (по умолчанию: текущая папка)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Только показать файлы с BOM, без фактического изменения",
    )

    args = parser.parse_args()
    target_path = Path(args.directory)

    if not target_path.exists():
        print(f"Ошибка: путь '{target_path}' не существует.", file=sys.stderr)
        sys.exit(1)

    if not target_path.is_dir():
        print(f"Ошибка: '{target_path}' не является каталогом.", file=sys.stderr)
        sys.exit(1)

    process_directory(target_path, dry_run=args.dry_run)


if __name__ == "__main__":
    main()