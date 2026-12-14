import os
import re
import sys
from pathlib import Path

# =========================================================================
# КОНФИГУРАЦИЯ ПУТЕЙ
# =========================================================================
BASE_DIR = Path(r"...")
OUTPUT_FILE = BASE_DIR / "instruction.md"

# =========================================================================
# ТОПОЛОГИЧЕСКИЕ СПИСКИ ЗАВИСИМОСТЕЙ (ekp_agg_deal_prov_ras)
# =========================================================================

# Топологический порядок таблиц (up.sql): step9 строго после step9_7
TABLE_PROV_RAS_ORDER = [
    "budm_ekp_data.ekp_agg_deal_prov_ras",
    "budm_ekp_transform.dlt_ekp_agg_deal_prov_ras",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step0",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step1",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step2",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step3",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step4",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step6",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step7",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step8",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step9_1",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step9_2",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step9_3",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step9_4",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step9_5",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step9_6",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step9_7",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step9",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step10",
    "budm_ekp_transform.tma_ekp_agg_deal_prov_ras_step11",
]

# Топологический порядок представлений (tvw_*): расчет по графу FROM/JOIN
TVW_PROV_RAS_ORDER = [
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step0",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step2",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step1",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step3_1",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step3_2",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step4",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step6",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step7",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step8",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step9_1",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step9_2",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step_tranche9_7",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step9_3",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step9_4",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step9_5",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step9_6",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step_erb9_7",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step9",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step10",
    "budm_ekp_transform.tvw_tma_ekp_agg_deal_prov_ras_step11",
    "budm_ekp_transform.tvw_ekp_agg_deal_prov_ras",
]


# =========================================================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ СОРТИРОВКИ
# =========================================================================
def natural_key(text: str):
    """Естественная сортировка чисел в строках: step2 идет раньше step10."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def sort_tables(group_name: str, tables: list[str]) -> list[str]:
    """Сортировка таблиц Пункта 1 с учетом топологии для prov_ras."""
    if group_name == "ekp_agg_deal_prov_ras":
        def tbl_key(tbl: str):
            if tbl in TABLE_PROV_RAS_ORDER:
                return (0, TABLE_PROV_RAS_ORDER.index(tbl))
            return (1, natural_key(tbl))

        return sorted(tables, key=tbl_key)
    return sorted(tables, key=natural_key)


def sort_transforms(transforms: list[str]) -> list[str]:
    """Сортировка вью Пункта 2 с учетом топологии для prov_ras."""

    def tvw_key(name: str):
        if name in TVW_PROV_RAS_ORDER:
            return (0, TVW_PROV_RAS_ORDER.index(name), [])
        return (1, 0, natural_key(name))

    return sorted(transforms, key=tvw_key)


# =========================================================================
# ОСНОВНОЙ ГЕНЕРАТОР ИНСТРУКЦИИ
# =========================================================================
def generate_deployment_guide(root_dir: Path) -> str:
    sub_entities = sorted([d for d in root_dir.iterdir() if d.is_dir()], key=lambda x: natural_key(x.name))

    # -------------------------------------------------------------------------
    # ПУНКТ 1. Создание таблиц (up.sql) с группировкой по родительской сущности
    # -------------------------------------------------------------------------
    sec1 = ["1. Выполнить скрипты создания таблиц (up.sql) из budm_ekp_data в следующем порядке:"]

    for entity in sub_entities:
        group_name = entity.name
        entity_tables = []

        for init_path in sorted(entity.rglob("001_init"), key=lambda p: natural_key(str(p))):
            if init_path.is_dir():
                has_up = (init_path / "up.sql").is_file()
                has_down = (init_path / "down.sql").is_file()
                if has_up and has_down:
                    tbl_name = init_path.parent.name
                    if tbl_name not in entity_tables:
                        entity_tables.append(tbl_name)

        if entity_tables:
            sec1.append(f"   - {group_name}")
            ordered_tables = sort_tables(group_name, entity_tables)
            for tbl in ordered_tables:
                sec1.append(f"     - {tbl}")

    # -------------------------------------------------------------------------
    # ПУНКТ 2. Создание трансформов (tvw*)
    # -------------------------------------------------------------------------
    sec2 = ["2. Выполнить скрипты создания трансформов:"]
    all_transforms = []

    for entity in sub_entities:
        entity_transforms = []
        for f in entity.rglob("*"):
            if f.is_file() and f.name.startswith("budm_ekp_transform.tvw"):
                file_title = f.stem if f.suffix.lower() == ".sql" else f.name
                if file_title not in entity_transforms:
                    entity_transforms.append(file_title)

        ordered_transforms = sort_transforms(entity_transforms)
        for t_name in ordered_transforms:
            if t_name not in all_transforms:
                all_transforms.append(t_name)

    for item in all_transforms:
        sec2.append(f"   - {item}")

    # -------------------------------------------------------------------------
    # ПУНКТ 3. Скрипты setting:
    # 1) settings__* (создание групп)
    # 2) settings_* (основные настройки)
    # 3) *_flow (строго в последнюю очередь!)
    # -------------------------------------------------------------------------
    sec3 = ["3. Выполнить скрипты setting в следующем порядке:"]

    for entity in sub_entities:
        group_name = entity.name

        all_files = [f for f in entity.rglob("*") if f.is_file() and f.name.startswith("settings_")]

        double_underscore = []
        regular_settings = []
        flow_settings = []

        for f in all_files:
            name_no_ext = f.stem if f.suffix.lower() == ".sql" else f.name

            # Проверяем суффикс _flow (независимо от префикса)
            if name_no_ext.endswith("_flow"):
                flow_settings.append(name_no_ext)
            elif f.name.startswith("settings__"):
                double_underscore.append(name_no_ext)
            elif f.name.startswith("settings_"):
                regular_settings.append(name_no_ext)

        # Дедупликация и сортировка внутри каждой из трех групп
        double_underscore = sorted(list(dict.fromkeys(double_underscore)), key=natural_key)
        regular_settings = sorted(list(dict.fromkeys(regular_settings)), key=natural_key)
        flow_settings = sorted(list(dict.fromkeys(flow_settings)), key=natural_key)

        # Строгая иерархия: Группы -> Параметры -> Потоки (_flow)
        ordered_files = double_underscore + regular_settings + flow_settings

        if ordered_files:
            sec3.append(f"   - {group_name}")
            for sf in ordered_files:
                sec3.append(f"     - {sf}")

    return "\n".join(sec1) + "\n\n" + "\n".join(sec2) + "\n\n" + "\n".join(sec3)


def main():
    print("--- СТАРТ ФОРМИРОВАНИЯ ИНСТРУКЦИИ ---", flush=True)
    print(f"Каталог сканирования: {BASE_DIR}", flush=True)

    if not BASE_DIR.exists():
        print(f"[ОШИБКА] Каталог не найден: {BASE_DIR}", flush=True)
        sys.exit(1)

    doc_content = generate_deployment_guide(BASE_DIR)

    try:
        OUTPUT_FILE.write_text(doc_content, encoding="utf-8")
        print(f"[УСПЕХ] Итоговый файл сохранен: {OUTPUT_FILE.resolve()}\n", flush=True)
    except Exception as exc:
        print(f"[ОШИБКА ПРИ СОХРАНЕНИИ ФАЙЛА]: {exc}\n", flush=True)

    print("=" * 70)
    print("ИТОГОВЫЙ ТЕКСТ ИНСТРУКЦИИ:")
    print("=" * 70)
    print(doc_content, flush=True)


if __name__ == "__main__":
    main()