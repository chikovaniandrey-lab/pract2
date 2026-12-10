import os
import sys
import json
import shutil
import argparse
import subprocess
import platform
import logging
from pathlib import Path
from configparser import ConfigParser
from datetime import datetime as dt

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
log_file = LOG_DIR / f"deploy_{dt.now().strftime('%Y%m%d_%H%M%S')}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("GraphikDeploy")

BROWSER_METADATA = {
    "yandex": {
        "name": "Яндекс.Браузер",
        "executable_name": "browser.exe",
        "winget_id": "Yandex.Browser",
    },
    "chrome": {
        "name": "Google Chrome",
        "executable_name": "chrome.exe",
        "winget_id": "Google.Chrome",
    },
    "firefox": {
        "name": "Mozilla Firefox",
        "executable_name": "firefox.exe",
        "winget_id": "Mozilla.Firefox",
    },
    "edge": {
        "name": "Microsoft Edge",
        "executable_name": "msedge.exe",
        "winget_id": "Microsoft.Edge",
    },
    "opera": {
        "name": "Opera",
        "executable_name": "opera.exe",
        "winget_id": "Opera.Opera",
    },
}

GRAPHIK_DEMO_CONFIG = {
    "server": {
        "host": "127.0.0.1",
        "port": "8000",
        "protocol": "http",
        "api_version": "demo",
    },
    "browser": {
        "name": "",
        "cache_dir": "",
        "print_labels": True,
    },
    "graphik": {
        "demo_mode": True,
        "config_version": "1.0",
    },
}


def list_available_browsers():
    print("\nПоддерживаемые браузеры:")
    print("-" * 40)
    for bid, info in BROWSER_METADATA.items():
        print(f"  {bid:10} - {info['name']}")
    print("-" * 40)


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Развёртывание АРМ для системы Graphik",
        epilog="Пример: python deploy_graphik.py --browser chrome",
    )
    parser.add_argument(
        "--browser", "-b",
        type=str,
        choices=list(BROWSER_METADATA.keys()),
        help="Выбор браузера для настройки АРМ",
    )
    parser.add_argument(
        "--list-browsers", "-l",
        action="store_true",
        help="Показать список поддерживаемых браузеров",
    )
    parser.add_argument(
        "--graphik-url",
        type=str,
        default="http://127.0.0.1:8000",
        help="URL базовой (демо) версии Graphik",
    )
    parser.add_argument(
        "--config",
        type=str,
        default="config_graphik.json",
        help="Путь к файлу конфигурации Graphik",
    )
    return parser.parse_args()


def check_system_requirements():
    """Проверка соответствия АРМ системным требованиям."""
    logger.info("Проверка системных требований...")
    errors = []

    # Проверка ОС
    if platform.system() != "Windows":
        errors.append(f"Требуется Windows, обнаружена: {platform.system()}")
        logger.error("Система не Windows")
    else:
        logger.info(f"ОС: {platform.system()} {platform.release()}")

    # Проверка ОЗУ
    try:
        import psutil
        ram_gb = psutil.virtual_memory().total / (1024 ** 3)
        logger.info(f"ОЗУ: {ram_gb:.2f} ГБ")
        if ram_gb < 8:
            errors.append(f"Требуется 8 ГБ ОЗУ, обнаружено {ram_gb:.2f} ГБ")
    except ImportError:
        logger.warning("psutil не установлен, пропускаю проверку ОЗУ")
    except Exception as e:
        errors.append(f"Ошибка проверки ОЗУ: {e}")

    # Проверка свободного места на диске C:
    try:
        stat = os.statvfs("C:")
        free_gb = stat.f_bavail * stat.f_frsize / (1024 ** 3)
        logger.info(f"Свободно на C:: {free_gb:.2f} ГБ")
        if free_gb < 64:
            errors.append(f"Требуется 64 ГБ свободно, обнаружено {free_gb:.2f} ГБ")
    except Exception as e:
        errors.append(f"Ошибка проверки диска: {e}")

    if errors:
        logger.warning(f"Системные требования не выполнены: {errors}")
        return False, errors

    logger.info("Все системные требования выполнены")
    return True, []


def find_browser_executable(browser_id):
    """Поиск исполняемого файла браузера в стандартных местах."""
    meta = BROWSER_METADATA.get(browser_id)
    if not meta:
        return None

    exe_name = meta["executable_name"]
    search_paths = [
        os.path.expandvars(r"%PROGRAMFILES%"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%"),
        os.path.expandvars(r"%LOCALAPPDATA%"),
    ]

    for base_dir in search_paths:
        if not base_dir:
            continue
        for root, dirs, files in os.walk(base_dir):
            if exe_name in files:
                return os.path.join(root, exe_name)
    return None


def check_browser_installed(browser_id):
    """Проверка, установлен ли браузер."""
    path = find_browser_executable(browser_id)
    if path:
        logger.info(f"Браузер найден: {path}")
        return True, path
    logger.warning(f"Браузер {browser_id} не найден")
    return False, None


def install_browser(browser_id):
    """Установка браузера через winget."""
    meta = BROWSER_METADATA.get(browser_id)
    if not meta:
        logger.error(f"Неизвестный браузер: {browser_id}")
        return False

    winget_id = meta["winget_id"]
    logger.info(f"Установка {meta['name']} через winget...")

    if not shutil.which("winget"):
        logger.error("winget не найден. Установите 'App Installer' из Microsoft Store.")
        return False

    try:
        result = subprocess.run(
            ["winget", "install", "--id", winget_id,
             "--accept-source-agreements", "--accept-package-agreements",
             "-e", "--silent"],
            capture_output=True, text=True, timeout=600,
        )
        if result.returncode == 0:
            logger.info(f"{meta['name']} успешно установлен")
            return True
        else:
            logger.error(f"Ошибка установки: {result.stderr}")
            return False
    except subprocess.TimeoutExpired:
        logger.error("Превышено время установки браузера")
        return False
    except OSError as e:
        logger.error(f"Ошибка запуска winget: {e}")
        return False


def get_browser_profile_dir(browser_id):
    """Возвращает путь к профилю браузера."""
    paths = {
        "yandex": os.path.expandvars(
            r"%LOCALAPPDATA%\Yandex\YandexBrowser\User Data"),
        "chrome": os.path.expandvars(
            r"%LOCALAPPDATA%\Google\Chrome\User Data"),
        "firefox": os.path.expandvars(
            r"%APPDATA%\Mozilla\Firefox\Profiles"),
        "edge": os.path.expandvars(
            r"%LOCALAPPDATA%\Microsoft\Edge\User Data"),
        "opera": os.path.expandvars(
            r"%APPDATA%\Opera Software\Opera Stable"),
    }
    return paths.get(browser_id)


def setup_browser_profile(browser_id):
    """Настройка профиля браузера для работы с Graphik."""
    logger.info(f"Настройка профиля браузера: {browser_id}")
    profile_dir = get_browser_profile_dir(browser_id)

    if not profile_dir:
        logger.error(f"Неизвестный профиль для браузера: {browser_id}")
        return False

    os.makedirs(profile_dir, exist_ok=True)

    # Локальное кэширование — создаём директорию и конфиг
    cache_dir = os.path.join(profile_dir, "GraphikCache")
    os.makedirs(cache_dir, exist_ok=True)

    # Настройка печати этикеток — создаём файл настроек
    print_config = {
        "printer_type": "label",
        "default_paper_size": "100x150mm",
        "auto_confirm": True,
    }
    print_config_path = os.path.join(profile_dir, "label_print_config.json")
    with open(print_config_path, "w", encoding="utf-8") as f:
        json.dump(print_config, f, indent=2, ensure_ascii=False)
    logger.info(f"Настройки печати этикеток сохранены: {print_config_path}")

    # Кэш-конфиг
    cache_config_path = os.path.join(profile_dir, "cache_config.json")
    with open(cache_config_path, "w", encoding="utf-8") as f:
        json.dump({"enabled": True, "max_size_mb": 512}, f, indent=2)
    logger.info(f"Конфиг кэширования сохранён: {cache_config_path}")

    logger.info(f"Профиль браузера {browser_id} настроен")
    return True


def copy_templates(target_dir=None):
    """Импорт шаблонов отчетных форм (Excel) из директории templates."""
    if target_dir is None:
        target_dir = os.path.join(os.path.expanduser("~"), "AppData", "Roaming", "Graphik", "templates")

    templates_source = BASE_DIR / "templates"

    if not templates_source.is_dir():
        logger.warning(f"Папка с шаблонами не найдена: {templates_source}")
        return []

    os.makedirs(target_dir, exist_ok=True)
    copied = []

    for xlsx in templates_source.glob("*.xlsx"):
        dst = os.path.join(target_dir, xlsx.name)
        try:
            shutil.copy2(str(xlsx), dst)
            copied.append(dst)
            logger.info(f"Шаблон скопирован: {xlsx.name}")
        except Exception as e:
            logger.error(f"Не удалось скопировать {xlsx.name}: {e}")

    logger.info(f"Скопировано {len(copied)} шаблонов в {target_dir}")
    return copied


def generate_graphik_config(graphik_url="http://127.0.0.1:8000"):
    """Генерация конфигурационного файла системы Graphik."""
    logger.info("Генерация конфигурационного файла Graphik...")

    config_dir = Path(os.environ.get("APPDATA", Path.home())) / "Graphik"
    config_dir.mkdir(parents=True, exist_ok=True)

    # Читаем пользовательскую конфигурацию если есть
    user_config_path = Path("config_graphik.json")
    user_config = {}
    if user_config_path.exists():
        try:
            with open(user_config_path, "r", encoding="utf-8") as f:
                user_config = json.load(f)
            logger.info(f"Загружена пользовательская конфигурация: {user_config_path}")
        except Exception as e:
            logger.warning(f"Ошибка загрузки {user_config_path}: {e}")

    # Формируем конфигурацию
    config = {
        "server": {
            "host": user_config.get("server_host", GRAPHIK_DEMO_CONFIG["server"]["host"]),
            "port": user_config.get("server_port", GRAPHIK_DEMO_CONFIG["server"]["port"]),
            "protocol": GRAPHIK_DEMO_CONFIG["server"]["protocol"],
            "api_version": GRAPHIK_DEMO_CONFIG["server"]["api_version"],
            "graphik_url": graphik_url,
        },
        "browser": {
            "name": SELECTED_BROWSER or "chrome",
            "cache_dir": str(config_dir / "cache"),
            "print_labels": GRAPHIK_DEMO_CONFIG["browser"]["print_labels"],
        },
        "graphik": {
            "demo_mode": GRAPHIK_DEMO_CONFIG["graphik"]["demo_mode"],
            "config_version": GRAPHIK_DEMO_CONFIG["graphik"]["config_version"],
        },
        "database": {
            "url": user_config.get("database_url", "sqlite:///graphik_demo.db"),
            "pool_size": user_config.get("pool_size", 5),
        },
        "debug": user_config.get("debug_mode", False),
    }

    # Создаём директорию кэша
    cache_dir = config_dir / "cache"
    cache_dir.mkdir(exist_ok=True)

    config_path = config_dir / "graphik_config.json"
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    logger.info(f"Конфигурация Graphik сохранена: {config_path}")
    return str(config_path)


def backup_old_configs():
    """Создание резервных копий старых конфигураций."""
    logger.info("Создание резервных копий конфигураций...")

    config_dir = Path(os.environ.get("APPDATA", Path.home())) / "Graphik"
    backup_dir = BASE_DIR / "backups" / f"config_{dt.now().strftime('%Y%m%d_%H%M%S')}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    backed_up = []

    if config_dir.is_dir():
        for item in config_dir.iterdir():
            if item.is_file():
                dst = backup_dir / item.name
                try:
                    shutil.copy2(str(item), str(dst))
                    backed_up.append(str(item))
                    logger.info(f"Бэкап создан: {item.name}")
                except Exception as e:
                    logger.error(f"Ошибка бэкапа {item.name}: {e}")
            elif item.is_dir() and item.name in ("cache", "templates"):
                dst = backup_dir / item.name
                try:
                    shutil.copytree(str(item), str(dst))
                    backed_up.append(str(item))
                    logger.info(f"Бэкап создан: {item.name}/")
                except Exception as e:
                    logger.error(f"Ошибка бэкапа {item.name}: {e}")

    logger.info(f"Создано {len(backed_up)} резервных копий в {backup_dir}")
    return backed_up


def install_python_packages(requirements_path="requirements.txt"):
    """Установка Python-пакетов из requirements.txt."""
    req = Path(requirements_path)
    if not req.is_file():
        logger.info(f"Файл {requirements_path} не найден, пропускаю установку пакетов")
        return []

    logger.info(f"Установка пакетов из {requirements_path}...")
    installed = []

    for line in req.read_text(encoding="utf-8").splitlines():
        pkg = line.strip()
        if not pkg or pkg.startswith("#"):
            continue

        logger.info(f"Установка: {pkg}")
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", pkg, "--quiet"],
            capture_output=True, text=True, timeout=600,
        )
        if result.returncode == 0:
            installed.append(pkg)
            logger.info(f"  {pkg} — успешно")
        else:
            logger.error(f"  {pkg} — ошибка: {result.stderr.strip()}")

    logger.info(f"Установлено {len(installed)} из {len(installed)} пакетов")
    return installed


def create_deploy_report(status, errors, installed_packages, copied_templates,
                         backed_up_configs, config_path):
    """Формирование отчёта о развертывании."""
    report = {
        "timestamp": dt.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": status,
        "errors": errors,
        "installed_packages": installed_packages,
        "copied_templates": copied_templates,
        "backed_up_configs": backed_up_configs,
        "graphik_config_path": config_path,
        "summary": {
            "errors_count": len(errors),
            "packages_count": len(installed_packages),
            "templates_count": len(copied_templates),
            "backups_count": len(backed_up_configs),
        },
    }

    # JSON-отчёт
    report_json_path = LOG_DIR / "deploy_report.json"
    with open(report_json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    logger.info(f"JSON-отчёт сохранён: {report_json_path}")

    # Текстовый отчёт
    lines = [
        "=" * 60,
        "ОТЧЁТ О РАЗВЁРТЫВАНИИ АРМ GRAPHIK",
        "=" * 60,
        f"Время:      {report['timestamp']}",
        f"Статус:     {status.upper()}",
        "",
        f"Ошибки ({len(errors)}):",
    ]
    if errors:
        for err in errors:
            lines.append(f"  [!] {err}")
    else:
        lines.append("  Нет")

    lines += [
        "",
        f"Пакеты ({len(installed_packages)}):",
    ]
    if installed_packages:
        for pkg in installed_packages:
            lines.append(f"  [+] {pkg}")
    else:
        lines.append("  Не устанавливались")

    lines += [
        "",
        f"Шаблоны ({len(copied_templates)}):",
    ]
    if copied_templates:
        for tmpl in copied_templates:
            lines.append(f"  [+] {tmpl}")
    else:
        lines.append("  Не копировались")

    lines += [
        "",
        f"Бэкапы ({len(backed_up_configs)}):",
    ]
    if backed_up_configs:
        for cfg in backed_up_configs:
            lines.append(f"  [*] {cfg}")
    else:
        lines.append("  Не создавались")

    lines += [
        "",
        f"Конфиг Graphik: {config_path}",
        "=" * 60,
    ]

    report_txt_path = LOG_DIR / "deploy_report.txt"
    with open(report_txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    logger.info(f"Текстовый отчёт сохранён: {report_txt_path}")

    return report


# ======================== ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ ========================
SELECTED_BROWSER = None
CONFIG = {}


def main():
    args = parse_arguments()

    if args.list_browsers:
        list_available_browsers()
        return

    if not args.browser:
        print("Ошибка: не указан браузер. Используйте --browser <название>")
        print("Для просмотра списка: python deploy_graphik.py --list-browsers")
        sys.exit(1)

    global SELECTED_BROWSER, CONFIG
    SELECTED_BROWSER = args.browser

    logger.info("=" * 60)
    logger.info("РАЗВЁРТЫВАНИЕ АРМ GRAPHIK")
    logger.info(f"Браузер: {BROWSER_METADATA[SELECTED_BROWSER]['name']} ({SELECTED_BROWSER})")
    logger.info(f"Graphik URL: {args.graphik_url}")
    logger.info(f"Конфиг: {args.config}")
    logger.info("=" * 60)

    errors = []
    installed_packages = []
    copied_templates = []
    backed_up_configs = []
    config_path = None

    # Шаг 1: Проверка системных требований
    logger.info("\n--- Шаг 1: Проверка системных требований ---")
    ok, req_errors = check_system_requirements()
    if not ok:
        errors.extend(req_errors)

    # Шаг 2: Проверка и установка браузера
    logger.info("\n--- Шаг 2: Проверка браузера ---")
    browser_ok, browser_path = check_browser_installed(SELECTED_BROWSER)
    if not browser_ok:
        logger.info("Браузер не найден. Попытка установки...")
        if install_browser(SELECTED_BROWSER):
            browser_ok, browser_path = check_browser_installed(SELECTED_BROWSER)
            if browser_ok:
                logger.info("Браузер успешно установлен")
            else:
                errors.append(f"Не удалось установить {BROWSER_METADATA[SELECTED_BROWSER]['name']}")
        else:
            errors.append(f"Не удалось установить {BROWSER_METADATA[SELECTED_BROWSER]['name']}")

    # Шаг 3: Настройка профиля браузера
    logger.info("\n--- Шаг 3: Настройка профиля браузера ---")
    if browser_ok and not setup_browser_profile(SELECTED_BROWSER):
        errors.append("Ошибка настройки профиля браузера")

    # Шаг 4: Установка Python-пакетов
    logger.info("\n--- Шаг 4: Установка Python-пакетов ---")
    installed_packages = install_python_packages(args.config)

    # Шаг 5: Копирование шаблонов
    logger.info("\n--- Шаг 5: Импорт шаблонов ---")
    copied_templates = copy_templates()

    # Шаг 6: Бэкап старых конфигураций
    logger.info("\n--- Шаг 6: Резервное копирование ---")
    backed_up_configs = backup_old_configs()

    # Шаг 7: Генерация конфигурации Graphik
    logger.info("\n--- Шаг 7: Генерация конфигурации Graphik ---")
    config_path = generate_graphik_config(args.graphik_url)
    if not config_path:
        errors.append("Ошибка генерации конфигурации Graphik")

    # Шаг 8: Формирование отчёта
    logger.info("\n--- Шаг 8: Формирование отчёта ---")
    status = "success" if not errors else "partial_failure"
    create_deploy_report(status, errors, installed_packages, copied_templates,
                         backed_up_configs, config_path or "N/A")

    logger.info("=" * 60)
    if not errors:
        logger.info("РАЗВЁРТЫВАНИЕ УСПЕШНО ЗАВЕРШЕНО")
    else:
        logger.warning(f"РАЗВЁРТЫВАНИЕ ЗАВЕРШЕНО С {len(errors)} ОШИБКАМИ")
        for err in errors:
            logger.error(f"  - {err}")
    logger.info("=" * 60)

    sys.exit(0 if not errors else 1)


if __name__ == "__main__":
    main()
