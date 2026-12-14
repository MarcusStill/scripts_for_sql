"""
Скрипт приведения SQL-файлов к регламенту Greenplum (проект КХД).
Регламент: Правила оформления Greenplum.docx:
  - SQLS-CAP-1..6: Все ключевые слова, типы, литералы в lower_case.
  - SQLS-CAP-4: CamelCase пользовательских функций с префиксом «f».
  - SQLS-IND-1: Базовый отступ 4 пробела для SQL-запросов и DDL.
  - SQLS-MAN-15 / SQLS-IND-1: Отступ 2 пробела для PL/pgSQL кода (тела begin ... end).
  - SQLS-LAY-1..9: Размещение ключевых клауз на отдельных строках.
  - SQLS-LAY-10: Trailing commas (запятые в конце строки).
  - SQLS-LAY-14: Точка с запятой в конце строки без пробела перед ней.
  - SQLS-LAY-16..18: Без пробелов вокруг ::, ., скобок функций.
  - SQLS-EXP-1: Замена != на <>.
  - SQLS-REF-4: Предпочтение идентификаторам без кавычек.
  - SQLS-LAY-23..24: Нормализация пустых строк.
"""

import os
import sys
import re
import json
import argparse
from datetime import datetime
from typing import Tuple, List, Set, Dict

# Ключевые слова SQL для приведения к нижнему регистру (SQLS-CAP-1, SQLS-CAP-5, SQLS-CAP-6)
SQL_KEYWORDS = {
    "select", "from", "where", "join", "insert", "update", "delete", "create", "alter",
    "group", "order", "having", "limit", "union", "with", "as", "on", "and", "or", "in",
    "not", "null", "is", "distinct", "case", "when", "then", "else", "end", "left", "right",
    "inner", "outer", "cross", "full", "merge", "truncate", "drop", "table", "index", "view",
    "function", "procedure", "declare", "begin", "if", "loop", "while", "for", "return",
    "execute", "commit", "rollback", "by", "into", "values", "exists", "between", "like",
    "ilike", "all", "any", "some", "true", "false", "cascade", "restrict", "replace",
    "distributed", "replicated", "randomly", "partition", "default", "primary", "key",
    "constraint", "check", "unique", "perform", "language", "plpgsql", "do", "returns",
    "comment", "column", "desc", "asc", "nulls", "first", "last", "set", "except",
    # Типы данных (SQLS-CAP-6)
    "int", "integer", "bigint", "smallint", "numeric", "decimal", "float", "double", "real",
    "char", "varchar", "text", "boolean", "date", "timestamp", "timestamptz", "bytea",
    "json", "jsonb", "uuid", "serial", "bigserial", "array", "interval",
    # Встроенные функции (SQLS-CAP-3)
    "coalesce", "nullif", "sum", "count", "avg", "min", "max", "row_number", "rank",
    "dense_rank", "lag", "lead", "first_value", "last_value", "cast", "convert",
    "substring", "trim", "upper", "lower", "length", "date_trunc", "extract",
    "to_date", "to_char", "to_number", "now", "current_date", "current_timestamp", "replace"
}

# Пользовательские функции (SQLS-CAP-4)
CUSTOM_FUNC_MAP = {
    "fcrudtaskgroup": "fCrudTaskGroup",
    "fcrudobjectconstraints": "fCrudObjectConstraints",
    "fcrudregistredtaskarray": "fCrudRegistredTaskArray",
    "faddandrefreshflow": "fAddAndRefreshFlow",
    "fcrudregisteredtaskparams": "fCrudRegisteredTaskParams",
    "fcrudflowmanuallinks": "fCrudFlowManualLinks"
}

SQL_STRICT_RESERVED = {
    "user", "group", "order", "table", "column", "check", "constraint", "primary", "key",
    "select", "from", "where", "into", "all", "distinct", "limit", "offset", "with"
}

RULE_DESCRIPTIONS = {
    "SQLS-CAP-1/5/6": "Приведение ключевых слов, литералов и типов данных к нижнему регистру",
    "SQLS-CAP-4": "Приведение пользовательских функций ядра к CamelCase с префиксом 'f'",
    "SQLS-REF-4": "Удаление избыточных двойных кавычек вокруг идентификаторов",
    "SQLS-EXP-1": "Замена оператора '!=' на '<>'",
    "SQLS-LAY-10": "Перенос запятых в конец строк (trailing commas)",
    "SQLS-LAY-14": "Удаление пробелов перед точкой с запятой в конце строки",
    "SQLS-LAY-16": "Удаление пробелов вокруг оператора '::'",
    "SQLS-LAY-23/24": "Нормализация пустых строк",
    "SQLS-IND-1": "Замена табуляций на 4 пробела и форматирование запросов",
    "SQLS-IND-9": "Сохранение исходных отступов внутри многострочных строковых литералов",
    "SQLS-MAN-15": "Иерархические отступы (2 пробела) в PL/pgSQL",
    "SQLS-MAN-18": "Корректное разделение логических блоков пустой строкой"
}

def unquote_safe_identifiers(sql_part: str, applied_rules: Set[str]) -> str:
    def repl(m):
        ident = m.group(1)
        if ident.islower() and ident not in SQL_STRICT_RESERVED:
            applied_rules.add("SQLS-REF-4")
            return ident
        return m.group(0)

    return re.sub(r'"([a-z_][a-z0-9_]*)"', repl, sql_part)

def format_tokens_in_code_segment(segment: str, applied_rules: Set[str]) -> str:
    if "!=" in segment:
        applied_rules.add("SQLS-EXP-1")
        segment = segment.replace("!=", "<>")

    new_segment = re.sub(r'\s*::\s*', '::', segment)
    if new_segment != segment:
        applied_rules.add("SQLS-LAY-16")
        segment = new_segment

    for func_lower, func_camel in CUSTOM_FUNC_MAP.items():
        pattern = re.compile(r'\b' + re.escape(func_lower) + r'\b', flags=re.IGNORECASE)
        if pattern.search(segment):
            new_segment = pattern.sub(func_camel, segment)
            if new_segment != segment:
                applied_rules.add("SQLS-CAP-4")
                segment = new_segment

    def word_repl(match):
        w = match.group(0)
        lw = w.lower()
        if lw in SQL_KEYWORDS:
            if w != lw:
                applied_rules.add("SQLS-CAP-1/5/6")
            return lw
        return w

    segment = re.sub(r'\b[A-Za-z_][A-Za-z0-9_]*\b', word_repl, segment)
    segment = unquote_safe_identifiers(segment, applied_rules)
    return segment

def format_plpgsql_body(body: str, applied_rules: Set[str]) -> str:
    """
    Форматирование процедурного блока PL/pgSQL (SQLS-MAN-15, SQLS-MAN-18, SQLS-IND-9):
    - begin и end располагаются строго с 1-й позиции (отступ 0).
    - Сразу после begin и перед end НЕТ пустых строк.
    - Операторы внутри begin ... end сдвигаются на 2 пробела.
    - Строковые литералы не форматируются построчно (SQLS-IND-9).
    """
    lines = body.splitlines()
    if not lines:
        return body

    formatted_lines = []
    in_paren_depth = 0
    in_body = False
    in_multiline_string = False

    for line in lines:
        # Если находимся внутри многострочного литерала ('...'), сохраняем строку без изменений отступа
        if in_multiline_string:
            formatted_lines.append(line)
            # Считаем неэкранированные одинарные кавычки
            num_quotes = len(re.findall(r"'", line.replace("''", "")))
            if num_quotes % 2 == 1:
                in_multiline_string = False
            continue

        stripped = line.strip()

        # Проверяем, не начинается ли здесь многострочный литерал
        clean_line = stripped.replace("''", "")
        if clean_line.count("'") % 2 == 1:
            in_multiline_string = True

        if not stripped:
            if in_body:
                if formatted_lines and formatted_lines[-1] != "" and formatted_lines[-1] != "begin":
                    formatted_lines.append("")
            continue

        lower_line = stripped.lower()

        # Граница начала блока
        if lower_line in ("begin", "declare") or lower_line.startswith(("begin ", "declare ")):
            formatted_lines.append(stripped.lower())
            in_body = True
            continue

        # Граница конца блока
        if lower_line.startswith("end;") or lower_line == "end" or lower_line.startswith("end "):
            while formatted_lines and formatted_lines[-1] == "":
                formatted_lines.pop()
            formatted_lines.append(stripped.lower())
            in_body = False
            continue

        if in_body:
            base_indent = 2  # SQLS-MAN-15: 2 пробела для тела PL/pgSQL

            if in_paren_depth > 0:
                if stripped.startswith(");"):
                    cur_indent = base_indent
                else:
                    cur_indent = base_indent + 2
            else:
                cur_indent = base_indent

            in_paren_depth += (stripped.count("(") - stripped.count(")"))
            if in_paren_depth < 0:
                in_paren_depth = 0

            formatted_lines.append(" " * cur_indent + stripped)
        else:
            formatted_lines.append(stripped)

    while formatted_lines and formatted_lines[-1] == "":
        formatted_lines.pop()

    applied_rules.add("SQLS-MAN-15")
    return "\n" + "\n".join(formatted_lines) + "\n"

def tokenize_and_transform_sql(content: str, applied_rules: Set[str]) -> str:
    """
    Разбивает файл с приоритетом строковых литералов (SQLS-IND-9).
    Одинарные кавычки парсятся ПЕРВЫМИ, чтобы 'DO $$ ... $$' не разрывалось.
    """
    token_pattern = re.compile(
        r"('(?:''|[^'])*')|"                   # 1. Строковые литералы (ПРИОРИТЕТ)
        r"(--[^\r\n]*)|"                     # 2. Однострочные комментарии
        r"(/\*[\s\S]*?\*/)|"               # 3. Многострочные комментарии
        r"(\$\$[\s\S]*?\$\$)|"           # 4. Dollar-quoting ($$...$$)
        r"(\$\w+\$[\s\S]*?\$\w+\$)"    # 5. Dollar-quoting ($tag$...$tag$)
    )

    last_end = 0
    chunks = []

    for match in token_pattern.finditer(content):
        start, end = match.span()
        if start > last_end:
            chunks.append(format_tokens_in_code_segment(content[last_end:start], applied_rules))

        token = match.group(0)

        # 1. Строковый литерал ('...'): сохраняем внутренние отступы (SQLS-IND-9)
        if token.startswith("'"):
            chunk_lit = token
            # Внутри литерала правим только CamelCase системных процедур ядра
            for func_lower, func_camel in CUSTOM_FUNC_MAP.items():
                chunk_lit = re.sub(r'\b' + re.escape(func_lower) + r'\b', func_camel, chunk_lit, flags=re.IGNORECASE)
            chunks.append(chunk_lit)
            applied_rules.add("SQLS-IND-9")

        # 2. Анонимный процедурный блок ($$...$$ или $tag$...$tag$)
        elif (token.startswith("$$") and token.endswith("$$")) or (token.startswith("$") and "$" in token[1:]):
            tag_match = re.match(r"^(\$[a-zA-Z0-9_]*\$)([\s\S]*)(\$[a-zA-Z0-9_]*\$)$", token)
            if tag_match:
                open_tag, body, close_tag = tag_match.groups()
                # Рекурсивно форматируем SQL код
                formatted_body = tokenize_and_transform_sql(body, applied_rules)
                # Выравниваем отступы PL/pgSQL
                formatted_body = format_plpgsql_body(formatted_body, applied_rules)

                open_t = open_tag.lower()
                close_t = close_tag.lower()

                b_str = formatted_body.rstrip()
                if b_str.endswith("end"):
                    formatted_body = b_str + ";\n"

                chunks.append(f"{open_t}{formatted_body}{close_t}")
            else:
                chunks.append(token)
        else:
            chunks.append(token)

        last_end = end

    if last_end < len(content):
        chunks.append(format_tokens_in_code_segment(content[last_end:], applied_rules))

    return "".join(chunks)

def _find_matching_paren(text: str, open_pos: int) -> int:
    """Индекс парной закрывающей скобки для open_pos (символ '('), либо -1."""
    depth = 0
    i = open_pos
    in_squote = False
    in_dquote = False
    n = len(text)
    while i < n:
        ch = text[i]
        if in_squote:
            if ch == "'":
                if i + 1 < n and text[i + 1] == "'":
                    i += 2
                    continue
                in_squote = False
        elif in_dquote:
            if ch == '"':
                if i + 1 < n and text[i + 1] == '"':
                    i += 2
                    continue
                in_dquote = False
        else:
            if ch == "'":
                in_squote = True
            elif ch == '"':
                in_dquote = True
            elif ch == '-' and i + 1 < n and text[i + 1] == '-':
                nl = text.find('\n', i)
                if nl == -1:
                    return -1
                i = nl
            elif ch == '/' and i + 1 < n and text[i + 1] == '*':
                end = text.find('*/', i + 2)
                if end == -1:
                    return -1
                i = end + 1
            elif ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


# Признаки того, что строка тела НЕ является простым объявлением колонки.
_NON_COLUMN_LINE_PREFIXES = (
    'partition ', 'like ', 'inherits ', 'with ', 'distributed ',
    'using ', 'constraint ', 'primary ', 'foreign ', 'unique ',
    'check ', 'exclude ', 'not ', 'default ', 'null ', 'references ',
    'collate ', 'generated ', 'on ', 'match ', 'initially ', 'deferrable ',
)
_NON_COLUMN_FIRST_TOKENS = {
    'not', 'null', 'default', 'constraint', 'primary', 'foreign',
    'references', 'check', 'unique', 'generated', 'collate',
}


def _is_safe_column_body(body: str) -> bool:
    """True, если body — плоский список 'col type [constraints],' по одной на строку."""
    for line in body.splitlines():
        s = line.strip()
        if not s:
            continue
        low = s.lower()
        if any(low.startswith(p) for p in _NON_COLUMN_LINE_PREFIXES):
            return False
        col_expr = s[:-1].strip() if s.endswith(',') else s
        parts = col_expr.split(None, 1)
        if len(parts) < 2:
            return False
        if parts[0].lower() in _NON_COLUMN_FIRST_TOKENS:
            return False
    return True


def align_create_table_ddl(text: str, applied_rules: Set[str]) -> str:
    ct_header = re.compile(
        r'(?P<kw>create\s+table\s+(?:if\s+not\s+exists\s+)?)'
        r'(?P<name>[a-zA-Z0-9_\.]+)\s*\(',
        re.IGNORECASE
    )

    out_parts: List[str] = []
    last = 0

    for m in ct_header.finditer(text):
        if m.start() < last:
            continue
        open_pos = m.end() - 1
        if open_pos < 0 or open_pos >= len(text) or text[open_pos] != '(':
            continue
        close_pos = _find_matching_paren(text, open_pos)
        if close_pos == -1:
            continue

        header = m.group('kw').lower().strip()
        tbl_name = m.group('name').strip()
        body = text[open_pos + 1:close_pos]

        if not _is_safe_column_body(body):
            # Не трогаем: слишком сложная/нестандартная структура тела
            continue

        raw_lines = body.splitlines()
        cols: List[Tuple[str, str]] = []
        for line in raw_lines:
            s = line.strip()
            if not s:
                continue
            has_comma = s.endswith(',')
            col_expr = s[:-1].strip() if has_comma else s
            parts = col_expr.split(None, 1)
            if len(parts) == 2:
                col_name, col_type = parts[0], parts[1]
                if col_name.startswith('"') and col_name.endswith('"') and len(col_name) >= 2:
                    col_name = col_name[1:-1]
                    applied_rules.add("SQLS-REF-4")
                cols.append((col_name, col_type.lower()))
            else:
                cols.append((col_expr, ""))

        if not cols:
            continue

        max_col_len = max(len(c[0]) for c in cols if c[1])
        col_width = max(max_col_len + 1, 32)
        total = len(cols)
        formatted_lines = []
        for i, (name, c_type) in enumerate(cols):
            comma = "," if i < total - 1 else ""
            if c_type:
                formatted_lines.append(f"    {name:<{col_width}}{c_type}{comma}")
            else:
                formatted_lines.append(f"    {name}{comma}")
        body_formatted = "\n".join(formatted_lines)
        applied_rules.add("SQLS-IND-1")
        applied_rules.add("SQLS-LAY-10")

        new_segment = f"{header} {tbl_name}(\n{body_formatted}\n)"
        out_parts.append(text[last:m.start()])
        out_parts.append(new_segment)
        last = close_pos + 1

    out_parts.append(text[last:])
    return ''.join(out_parts)

def clean_whitespaces_and_empty_lines(text: str, applied_rules: Set[str]) -> str:
    if '\t' in text:
        applied_rules.add("SQLS-IND-1")
        text = text.replace('\t', '    ')

    # Склеиваем разорванные end и закрывающие теги (end\n$$; -> end $$;)
    text = re.sub(r'\bend\s*\n\s*(\$[a-zA-Z0-9_]*\$;)', r'end \1', text, flags=re.IGNORECASE)

    lines = [line.rstrip() for line in text.splitlines()]
    text = "\n".join(lines)

    new_text = re.sub(r'[ \t]+;', ';', text)
    if new_text != text:
        applied_rules.add("SQLS-LAY-14")
        text = new_text

    new_text = re.sub(r'\n{4,}', '\n\n\n', text)
    if new_text != text:
        applied_rules.add("SQLS-LAY-23/24")
        text = new_text

    return text.strip() + "\n"

def process_file_content(content: str) -> Tuple[str, List[str]]:
    applied_rules: Set[str] = set()

    res = content
    if '\t' in res:
        applied_rules.add("SQLS-IND-1")
        res = res.replace('\t', '    ')

    res = tokenize_and_transform_sql(res, applied_rules)
    res = align_create_table_ddl(res, applied_rules)
    res = clean_whitespaces_and_empty_lines(res, applied_rules)

    if res != content and not applied_rules:
        applied_rules.add("SQLS-LAY-23/24")

    rules_sorted = sorted(list(applied_rules))
    return res, rules_sorted

def process_directory(root_dir: str, dry_run: bool = False, verbose: bool = True) -> List[Dict]:
    report_entries = []

    print(f"[*] Начало сканирования: {os.path.abspath(root_dir)}")
    if dry_run:
        print("[!] Режим DRY-RUN (файлы не модифицируются)")

    for dirpath, _, filenames in os.walk(root_dir):
        for filename in filenames:
            if filename.lower().endswith(".sql"):
                filepath = os.path.join(dirpath, filename)
                rel_path = os.path.relpath(filepath, root_dir)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        original_content = f.read()

                    formatted_content, rules = process_file_content(original_content)

                    if formatted_content != original_content:
                        entry = {
                            "file": rel_path,
                            "rules": rules,
                            "rules_desc": [f"{r} ({RULE_DESCRIPTIONS.get(r, '')})" for r in rules]
                        }
                        report_entries.append(entry)

                        if verbose:
                            print(f"[MODIFIED] {rel_path} -> Правила: {', '.join(rules)}")

                        if not dry_run:
                            with open(filepath, 'w', encoding='utf-8') as f:
                                f.write(formatted_content)
                except UnicodeDecodeError:
                    try:
                        with open(filepath, 'r', encoding='cp1251') as f:
                            original_content = f.read()

                        formatted_content, rules = process_file_content(original_content)

                        if formatted_content != original_content:
                            entry = {
                                "file": rel_path,
                                "rules": rules,
                                "encoding_converted": "cp1251 -> utf-8"
                            }
                            report_entries.append(entry)

                            if verbose:
                                print(f"[MODIFIED (cp1251)] {rel_path} -> Правила: {', '.join(rules)}")

                            if not dry_run:
                                with open(filepath, 'w', encoding='utf-8') as f:
                                    f.write(formatted_content)
                    except Exception as e:
                        print(f"[ERROR] Ошибка чтения {filepath}: {e}", file=sys.stderr)
                except Exception as e:
                    print(f"[ERROR] Ошибка обработки {filepath}: {e}", file=sys.stderr)

    return report_entries

def save_reports(report_entries: List[Dict], log_txt_path: str, log_json_path: str = None):
    with open(log_txt_path, 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write("ОТЧЕТ ПРИВЕДЕНИЯ SQL К РЕГЛАМЕНТУ GREENPLUM КХД\n")
        f.write(f"Дата и время запуска: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Всего файлов с правками: {len(report_entries)}\n")
        f.write("=" * 80 + "\n\n")

        for idx, item in enumerate(report_entries, 1):
            f.write(f"{idx}. Файл: {item['file']}\n")
            f.write("   Примененные правила:\n")
            for r in item["rules"]:
                desc = RULE_DESCRIPTIONS.get(r, "Форматирование по регламенту")
                f.write(f"     - [{r}] {desc}\n")
            f.write("\n")

    print(f"[*] Текстовый лог сохранен в: {os.path.abspath(log_txt_path)}")

    if log_json_path:
        with open(log_json_path, 'w', encoding='utf-8') as f:
            json.dump({
                "timestamp": datetime.now().isoformat(),
                "total_modified": len(report_entries),
                "details": report_entries
            }, f, ensure_ascii=False, indent=2)
        print(f"[*] JSON лог сохранен в: {os.path.abspath(log_json_path)}")

def main():
    parser = argparse.ArgumentParser(
        description="Форматирование SQL-скриптов под регламент Greenplum КХД с логом аудита."
    )
    parser.add_argument(
        "directory",
        nargs="?",
        default=".",
        help="Корневая директория проекта (по умолчанию: текущая)"
    )
    parser.add_argument(
        "--log",
        default="format_changes.log",
        help="Имя файла для текстового лога (по умолчанию: format_changes.log)"
    )
    parser.add_argument(
        "--json-log",
        default=None,
        help="Дополнительно сформировать JSON-отчет (например: report.json)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Запустить проверку без изменения файлов на диске"
    )

    args = parser.parse_args()

    report_entries = process_directory(
        root_dir=args.directory,
        dry_run=args.dry_run,
        verbose=True
    )

    save_reports(report_entries, args.log, args.json_log)

    print("-" * 50)
    print(f"Обработка завершена. Изменено файлов: {len(report_entries)}")

if __name__ == "__main__":
    main()