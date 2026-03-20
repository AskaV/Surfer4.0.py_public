plan=r"""
    +----------------------------------------------------------+
    | Empty row                                                |
    +----------------------------------------------------------+
    | Grey row                                                 |
    +-------+----------+----------+---------+------------------+
    |0-empty|1-checkbox|2-shop_cat|3-L_categ|4-shop_description|
    +-------+----------+----------+---------+------------------+ """

#     еще добавить в новый серфер открывание 500 магазинов на странице

import re
import json
import requests
import platform
import time
from datetime import datetime
from selenium import webdriver #python -m pip install selenium
from selenium.webdriver.common.by import By                        # page loading
from selenium.webdriver.support.wait import WebDriverWait          # page loading
from selenium.webdriver.support import expected_conditions as EC   # page loading
from selenium.webdriver import ActionChains                      # to send key combinations
from selenium.webdriver.common.keys import Keys 
from selenium.common.exceptions import TimeoutException

# Глобальные переменные для хранения конфигураций и данных
CONFIG = {}
KEY_VALUES = {}
OS_MODE = platform.system().lower()  # Определение ОС: windows или raspberry
VPN_STATUS = "off"  # VPN статус: off или on
DRIVER = None  # Selenium WebDriver
ROWS_OFFERS = {}  # Словарь для хранения предложений строк

class ProgramUtilities:
    """ Класс, содержащий вспомогательные функции программы."""

    @staticmethod
    def load_data(file_path, data_type):
        """ Загружает данные из файла и сохраняет их в переданной переменной. """
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                data = json.load(file)
                return data
        except Exception as e:
            print(f"Ошибка при загрузке {data_type}: {e}")

    @staticmethod
    def is_within_working_hours():
        """ Проверяет, находится ли текущее время в пределах рабочего дня. :return: True - если в пределах, иначе False. """
        now = datetime.now()
        current_time = int(now.strftime("%H%M"))  # Текущее время в формате HHMM
        return int(CONFIG['working_start_time']) <= current_time <= int(CONFIG['working_end_time'])

class SiteManager:
    """ Класс для обработки операций, связанных с сайтами. """

    @staticmethod
    def open_site():
        global DRIVER
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        url = CONFIG['line_log_with_vpn'] if VPN_STATUS == "on" else CONFIG['line_log_no_vpn']
        login = CONFIG.get('username', 'default_login')
        password = CONFIG.get('password', 'default_password')

        print(f"[{OS_MODE.upper()}] Открываю сайт из файла конфигурации...")
        try:
            options = webdriver.ChromeOptions()
            options.add_argument("--disable-usb-keyboard-detect")
            DRIVER = webdriver.Chrome(options=options)
            DRIVER.get(url)

            # Ввод логина и пароля
            DRIVER.find_element(By.NAME, value="_username").send_keys(login)
            DRIVER.find_element(By.NAME, value="_password").send_keys(password)
            DRIVER.find_element(By.NAME, value="_submit").click()

            # Ожидание загрузки страницы и ресайз параметра 500
            wait = WebDriverWait(DRIVER, 30)
            wait.until(EC.element_to_be_clickable((By.ID, 'approve-action')))
            wait.until(EC.invisibility_of_element_located((By.ID, "load_jqGrid")))
            DRIVER.refresh()
            DRIVER.find_element(by=By.XPATH, value="//*[@id=\"jqGridPager_center\"]/table/tbody/tr/td[8]/select/option[4]").click()

            # Ожидание полной загрузки страницы
            wait.until(EC.presence_of_element_located((By.TAG_NAME, 'body')))
            print("Страница полностью загружена.")
        except Exception as e:
            print(f"Ошибка при открытии сайта через Selenium: {e}")

class TelegramNotifier:
    """ Класс для отправки сообщений в Telegram. """

    @staticmethod
    def send_message(message):

        try:
            chat_id = CONFIG.get('Al_teelegram_chat_id')
            bot_token = CONFIG.get('Al_teelegram_bot_token')
            if not chat_id or not bot_token:
                print("Ошибка: chat_id или bot_token отсутствуют в конфигурации.")
                return

            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            payload = {
                'chat_id': chat_id,
                'text': message
            }
            response = requests.post(url, json=payload)

            if response.status_code == 200:
                print("Сообщение успешно отправлено в Telegram.")
            else:
                print(f"Ошибка при отправке сообщения: {response.text}")
        except Exception as e:
            print(f"Исключение при отправке сообщения в Telegram: {e}")

class ShopRowProcessor:
    """ Класс для обработки строк у магазина. """

    # Глобальный словарь для учета ошибок
    error_cache = {
        "skip_filter": set(),
        "check_price": set()
    }

    @staticmethod
    def process_rows(shop_name, shop_count, special_processing, blocked_words):
        """ Управляет процессом обработки строк для магазина. """
        global KEY_VALUES
        row_selected = False  # Флаг для проверки выделенных строк
        rows = ShopRowProcessor.extract_rows()

        for row in rows[2:]:
            columns = ShopRowProcessor.extract_columns(row)
            if columns:
                shopC, lineC, descr, descr2, price = columns
                if len(rows) < 20 and (datetime.now().minute <= 10 or datetime.now().minute >= 40):
                    try:
                        ShopRowProcessor.select_checkbox(row)
                    except Exception as e:
                        print(f"Ошибка при подтверждении строк для магазина {shop_name}: {e}")

                if ShopRowProcessor.skip_filter(shop_name, blocked_words, descr, descr2):
                    ShopRowProcessor.save_unconfirmed_row(row)
                    continue
                if ShopRowProcessor.check_price(shop_name, price):
                    ShopRowProcessor.save_unconfirmed_row(row)
                    continue

                if lineC in special_processing:
                    if ShopRowProcessor.special_process_row(row, shopC, lineC, descr, descr2):
                        ShopRowProcessor.select_checkbox(row)  # Вызов метода выделения чекбокса
                        row_selected = True
                    else:
                        ShopRowProcessor.save_unconfirmed_row(row)

                # Обработка магазинов с количеством строк больше 500
                # if len(rows) > 500:
                #     #ShopRowProcessor.handle_large_shop(row, shopC, lineC, descr, descr2)  #ToDo
                else:
                    if ShopRowProcessor.standard_process_row(lineC, descr, descr2):
                        ShopRowProcessor.select_checkbox(row)  # Вызов метода выделения чекбокса
                        row_selected = True
                    else:
                        ShopRowProcessor.save_unconfirmed_row(row)

        # Если хотя бы одна строка была выделена, нажимаем кнопку
        if row_selected:
            ShopRowProcessor.click_green_button()
            wait = WebDriverWait(DRIVER, 30)  

            try:
                # Ждём появления сообщения
                wait.until(EC.visibility_of_element_located((By.CLASS_NAME, 'toast-success')))
            except TimeoutException:
                # Логика в случае, если сообщение не появилось
                print("Сообщение не появилось, продолжаем выполнение программы.")

        # Сохраняем предложения раз в час
        ShopRowProcessor.save_offers_to_file()

    @staticmethod
    def save_unconfirmed_row(row):
        """ Сохраняет неподтвержденные строки для дальнейшего анализа. """
        #print(f"[TODO] Сохранение неподтвержденной строки для магазина {shop_name}. Причина: {reason}")
        global ROWS_OFFERS
        # Добавление данных в структуру rows_offers
        columns = ShopRowProcessor.extract_columns(row)
        if columns:
            shopC, lineC, descr, descr2, _ = columns
            brand_pattern = re.compile(r'^\S+\.\S+')
            descr = re.sub(brand_pattern, '', descr).strip()[:40]  # Удаляем бренд и ограничиваем длину
            descr2 = re.sub(brand_pattern, '', descr2).strip()[:40]  # Удаляем бренд и ограничиваем длину

            ROWS_OFFERS.setdefault(lineC, []).append(descr)
            ROWS_OFFERS[lineC].append(descr2)

    @staticmethod
    def save_offers_to_file():
        """ Сохраняет предложения в файл processing/rowsOffers.json раз в час. """
        if datetime.now().minute <= 1:
            #print("Сохранение предложений в файл processing/rowsOffers.json...")
            try:
                # Удаляем дубликаты и готовим данные для сохранения
                for key in ROWS_OFFERS:
                    ROWS_OFFERS[key] = list(set(ROWS_OFFERS[key]))

                # Загружаем существующий файл, если он есть
                try:
                    with open("processing/rowsOffers.json", "r", encoding="utf-8") as f:
                        existing_data = json.load(f)
                except FileNotFoundError:
                    existing_data = {}

                # Обновляем существующий файл новыми данными
                for key, values in ROWS_OFFERS.items():
                    if key in existing_data:
                        existing_data[key].extend(values)
                        existing_data[key] = list(set(existing_data[key]))  # Удаляем дубликаты
                    else:
                        existing_data[key] = values

                # Сохраняем обновленные данные в файл
                with open("processing/rowsOffers.json", "w", encoding="utf-8") as f:
                    json.dump(existing_data, f, ensure_ascii=False, indent=4)
                #print("Предложения успешно сохранены.")
            except Exception as e:
                print(f"Ошибка при сохранении предложений: {e}")

    @staticmethod
    def extract_columns(row):
        """ Извлекает и возвращает данные столбцов для указанной строки. """
        try:
            columns = row.find_elements(By.TAG_NAME, 'td')
            if len(columns) >= 6:
                shopC = columns[2].text.strip().lower()  
                lineC = columns[3].text.strip().lower()   
                descr = columns[4].text.strip().lower()  
                descr2 = columns[5].text.strip().lower() 
                price = columns[6].text.strip().lower()  
                return shopC, lineC, descr, descr2, price
        except Exception as e:
            #print(f"Ошибка при извлечении столбцов строки: {e}")
            print(f"Ошибка при извлечении столбцов строки")
        return None

    @staticmethod
    def skip_filter(shop_name, blocked_words, descr, descr2):
        """ Проверяет, нужно ли пропускать строку из-за наличия запрещенных слов в описании. """
        try:
            for word in blocked_words:
                if word in descr or word in descr2:
                    error_key = (shop_name, f"skip_filter: {word}")
                    if error_key not in ShopRowProcessor.error_cache["skip_filter"]:
                        #TelegramNotifier.send_message(f"В магазине {shop_name} обнаружено запрещенное слово: {word}")
                        ShopRowProcessor.error_cache["skip_filter"].add(error_key)
                        print(f"Строка пропущена из-за запрещенного слова: {word} в магазине {shop_name}")
                    return True
        except Exception as e:
            print(f"Ошибка при проверке строки: {e}")
        return False

    @staticmethod
    def check_price(shop_name, price):
        """ Проверяет, нужно ли пропускать строку из-за низкой цены. """
        try:
            if price and float(price) < 2:
                error_key = (shop_name, f"check_price: {price}")
                if error_key not in ShopRowProcessor.error_cache["check_price"]:
                    #TelegramNotifier.send_message(f"В магазине {shop_name} обнаружена строка с ценой меньше 2: {price}")
                    ShopRowProcessor.error_cache["check_price"].add(error_key)
                    print(f"Строка пропущена из-за низкой цены: {price} в магазине {shop_name}")
                return True
        except Exception as e:
            print(f"Ошибка при проверке цены: {e}")
        return False

    @staticmethod
    def select_checkbox(row):
        """ Выделяет чекбокс для указанной строки. """
        try:
            checkbox = row.find_element(By.XPATH, ".//td[@role='gridcell']//input[@type='checkbox']")
            if not checkbox.is_selected():
                ActionChains(DRIVER).key_down(Keys.CONTROL).click(checkbox).key_up(Keys.CONTROL).perform()
        except Exception as e:
            print(f"Ошибка при выделении чекбокса: {e}")

    @staticmethod
    def click_green_button():
        """ Нажимает зеленую кнопку для подтверждения выделенных строк. """
        try:
            button = DRIVER.find_element(by=By.XPATH, value='//*[@id="approve-action"]')
            button.click()
            time.sleep (1)
            #print("Кнопка нажата, ожидание подтверждения...")
            WebDriverWait(DRIVER, 10).until(
                EC.invisibility_of_element_located((By.ID, "load_jqGrid"))
            )
        except Exception as e:
            print(f"Ошибка при нажатии зеленой кнопки: {e}")

    @staticmethod
    def extract_rows():
        """ Извлекает строки из текущего магазина."""
        try:
            table = DRIVER.find_element(By.XPATH, '//*[@id="jqGrid"]')
            rows = table.find_elements(By.TAG_NAME, 'tr')
            filtered_rows = [row for row in rows if row.get_attribute('id') != "jqGridhead_0_1"]

            return filtered_rows

        except Exception as e:
            print(f"Ошибка при извлечении строк: {e}")
            return []

    @staticmethod
    def special_process_row(row, shopC, lineC, descr, descr2):
        """ Выполняет специальную обработку строки. """
        #print(f"Специальная обработка строки: {row.text}")
        try:
            if lineC == 'грузовые шины':
                pattern = re.compile(r'r\d{2}[,.]\d{1,2}\D')
                if pattern.search(descr) or pattern.search(descr2):
                    return True

            elif lineC == 'шины':
                pattern = re.compile(r'r\d{2}([^,^0-9]|$)')
                if pattern.search(descr) or pattern.search(descr2):
                    return True

            elif lineC == 'колесные диски':
                if lineC == shopC:
                    return True

            elif lineC == 'мотошины':
                if lineC == shopC:
                    return True

            return False
        except Exception as e:
            print(f"Ошибка при обработке строки: {e}")
        return False

    @staticmethod
    def check_two_word_match(first_word, last_word, text):
        """ Проверяет, находятся ли первое и последнее слово в тексте с расстоянием до 4 слов между ними."""
        words = text.split()  # Разбиваем текст на слова
        for i, word in enumerate(words):
            if word == first_word:
                # Проверяем следующие 4 слова после первого
                next_words = words[i+1:i+5]  # Берём до 4 слов
                if last_word in next_words:
                    return True
        return False

    @staticmethod
    def handle_large_shop(row, shopC, lineC, descr, descr2):
        pass
        
    @staticmethod
    def standard_process_row(lineC, descr, descr2):
        """ Выполняет стандартную обработку строки. """
        try:
            if lineC in KEY_VALUES:
                values = KEY_VALUES[lineC]
                for value in values:
                    value = value.lower()
                    if value in descr or value in descr2:
                        return True
                    
                    # Разделяем значение на слова
                    value_parts = value.split()
                    if len(value_parts) == 2:  # Если значение состоит из двух слов
                        first_word, last_word = value_parts[0], value_parts[1]
                        # Проверяем с расстоянием до 4 слов между словами
                        if ShopRowProcessor.check_two_word_match(first_word, last_word, descr) or \
                        ShopRowProcessor.check_two_word_match(first_word, last_word, descr2):
                            return True
            else:
                print(f"Ключ {lineC} отсутствует в глобальной переменной.")
        except Exception as e:
            print(f"Ошибка при обработке строки: {e}")
        return False

class ProgramLogic:
    """ Класс, содержащий основную логику программы. """

    @staticmethod
    def get_driver():
        """ Проверяет и инициализирует Selenium WebDriver."""
        global DRIVER
        if not DRIVER:
            #print("Selenium WebDriver не инициализирован. Открываем сайт...")
            SiteManager.open_site()
        return DRIVER

    @staticmethod
    def get_shops_list():
        """ Получает список магазинов с текущей страницы, фильтрует по ключу 'badShops', и сортирует магазины по количеству строк. """
        try:
            DRIVER.refresh()
            dropdown_menu = DRIVER.find_element(By.XPATH, '//*[@id="page-content-wrapper"]/div/div/div/div[1]/div/div/div[1]/div/div/select')
            digit = re.compile(r'\(\d+\)')
            bad_shops = CONFIG.get("badShops", [])
            filtered_shops = {}

            for option in dropdown_menu.find_elements(By.TAG_NAME, 'option'):
                shop_name = re.sub(r'\s*(\(\S* \S*\) )?\(\d*\)', '', option.text).lower()
                if any(bad_word.lower() in shop_name for bad_word in bad_shops):
                    continue
                result = digit.search(option.text)
                if result:
                    count = int(result.group(0)[1:-1])
                    filtered_shops[shop_name] = count

            # Сортируем магазины по числовым значениям
            sorted_shops = {k: v for k, v in sorted(filtered_shops.items(), key=lambda item: item[1])}
            return sorted_shops
        except Exception as e:
            print(f"Ошибка при получении списка магазинов: {e}")
            return {}

    @staticmethod
    def execute_logic():
        """ Координирует выполнение всех операций в логике программы."""
        print(f"Начало выполнения логики: {datetime.now()}")
        ProgramLogic.get_driver()
        shops_list = ProgramLogic.get_shops_list()

        # Обработка каждого магазина
        for shop_name, shop_count in shops_list.items():
            time.sleep(2)
            ProgramLogic.open_shop_page(shop_name, shop_count)
            ShopRowProcessor.process_rows( shop_name, shop_count, CONFIG['special_processing'], CONFIG['bloked_words_in_description'])
        k = 4

    @staticmethod
    def open_shop_page(shop_name, shop_count):
        """ Открывает страницу конкретного магазина """
        #print(f"Обработка магазина: {shop_name} с количеством: {shop_count}")
        try:
            shop = DRIVER.find_element(By.XPATH, '//*[@id="page-content-wrapper"]/div/div/div/div[1]/div/div/div[1]/div/div/select')
            
            for option in shop.find_elements(By.TAG_NAME, 'option'):
                if shop_name.lower() in option.text.lower():
                    option.click()
                    wait = WebDriverWait(DRIVER, 30)
                    wait.until(EC.invisibility_of_element_located((By.ID, "load_jqGrid")))                      
                    break
        except TimeoutException as e:
            print(f"TimeoutException при обработке магазина {shop_name}: {e}")        
        except Exception as e:
            print(f"Ошибка при открытии магазина {shop_name}: {e}")

def main():
    CONFIG_FILE = "utils/config.json"
    KEY_VALUES_FILE = "utils/Curent_key-values.json"

    # 1. Загружаем конфигурации в глобальные переменные
    global CONFIG, KEY_VALUES 
    CONFIG = ProgramUtilities.load_data(CONFIG_FILE, 'конфигурации')
    KEY_VALUES = ProgramUtilities.load_data(KEY_VALUES_FILE, 'ключ-значений')

    while True:
        # 2. Проверяем рабочий день (понедельник — пятница (0-4)). 
        while not datetime.now().weekday() < 5: 
            TelegramNotifier.send_message("Сегодня не рабочий день. Ожидание следующего рабочего дня...")
            time.sleep(28800)  # Проверяем раз в 8 часов

        # 3. Проверяем время рабочего дня
        last_notification_time = None
        while not ProgramUtilities.is_within_working_hours():
            current_time = datetime.now()
            if not last_notification_time or (current_time - last_notification_time).total_seconds() >= 14400:  # Отправляем раз в 4 часа
                TelegramNotifier.send_message("Вне рабочего времени. Ожидание начала рабочего дня...")
            last_notification_time = current_time
            time.sleep(600)  # Проверяем раз в 10 минут 

        # 4. Выполняем основную логику до конца рабочего дня
        TelegramNotifier.send_message("Рабочий день начался. Surfer v4.0 initialized.")
        while ProgramUtilities.is_within_working_hours():
            ProgramLogic.execute_logic()
            print(f"Основная логика выполнена. Время: {datetime.now().strftime('%H:%M')}. Ожидание следующего цикла...")
            if datetime.now().minute <= 4:
                TelegramNotifier.send_message(f"Основная логика выполнена. Время: {datetime.now().strftime('%H:%M')}. Ожидание следующего цикла...")

            time.sleep(int(CONFIG.get('breaks_time', 2)) * 60)
        TelegramNotifier.send_message("Рабочий день завершен. Surfer v4.0 closed")
        global DRIVER

        if DRIVER:
            DRIVER.quit()
            DRIVER = None
            print("Браузер закрыт.")

        print(f"Рабочий день завершен. Время: {datetime.now().strftime('%H:%M')}. Перезагрузка программы...")

if __name__ == '__main__':
    main()