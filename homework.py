import logging
import os
import random
import sys
import time
from http import HTTPStatus

import requests
import vk_api
from dotenv import load_dotenv

from exceptions import EmptyResponseError, EndpointError

load_dotenv()


PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
VK_TOKEN = os.getenv('VK_TOKEN')
VK_USER_ID = os.getenv('VK_USER_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}

HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.',
}

logger = logging.getLogger(__name__)


def check_tokens():
    """Проверяет наличие всех необходимых переменных окружения."""
    tokens = (
        ('PRACTICUM_TOKEN', PRACTICUM_TOKEN),
        ('VK_TOKEN', VK_TOKEN),
        ('VK_USER_ID', VK_USER_ID),
    )
    missing = [name for name, value in tokens if value is None]
    if missing:
        logger.critical(
            'Отсутствуют обязательные переменные окружения: '
            f'{", ".join(missing)}. Программа принудительно остановлена.'
        )
        return False
    return True


def send_message(vk, message):
    """Отправляет сообщение в VK-чат пользователя."""
    logger.debug(f'Начало отправки сообщения в VK: "{message}"')
    try:
        vk.messages.send(
            user_id=VK_USER_ID,
            message=message,
            random_id=random.randint(1, 2 ** 31),
        )
    except Exception as error:
        logger.error(f'Не удалось отправить сообщение в VK: {error}')
        return False
    logger.debug(f'Бот отправил сообщение: "{message}"')
    return True


def get_api_answer(timestamp):
    """Делает запрос к эндпоинту API сервиса Практикум.Домашка."""
    request_params = {
        'url': ENDPOINT,
        'headers': HEADERS,
        'params': {'from_date': timestamp},
    }
    logger.debug(
        'Начало запроса к API. Адрес: {url}, заголовки: {headers}, '
        'параметры: {params}.'.format(**request_params)
    )
    try:
        response = requests.get(**request_params)
    except requests.RequestException as error:
        raise ConnectionError(
            'Сбой при запросе к эндпоинту {url} с параметрами {params}: '
            '{error}'.format(error=error, **request_params)
        )
    if response.status_code != HTTPStatus.OK:
        raise EndpointError(
            f'Эндпоинт {ENDPOINT} вернул неожиданный код ответа: '
            f'{response.status_code}.'
        )
    return response.json()


def check_response(response):
    """Проверяет ответ API на соответствие документации."""
    if not isinstance(response, dict):
        raise TypeError(
            f'Ответ API должен быть словарём, получен {type(response)}.'
        )
    if 'homeworks' not in response:
        raise EmptyResponseError('В ответе API нет ключа "homeworks".')
    homeworks = response['homeworks']
    if not isinstance(homeworks, list):
        raise TypeError(
            'Под ключом "homeworks" должен быть список, '
            f'получен {type(homeworks)}.'
        )
    return homeworks


def parse_status(homework):
    """Формирует сообщение о статусе конкретной домашней работы."""
    if not isinstance(homework, dict):
        raise TypeError(
            f'Домашняя работа должна быть словарём, получен {type(homework)}.'
        )
    if 'homework_name' not in homework:
        raise KeyError('В ответе API нет ключа "homework_name".')
    if 'status' not in homework:
        raise KeyError('В ответе API нет ключа "status".')
    homework_name = homework['homework_name']
    status = homework['status']
    if status not in HOMEWORK_VERDICTS:
        raise ValueError(f'Неизвестный статус работы: {status}')
    verdict = HOMEWORK_VERDICTS[status]
    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""
    if not check_tokens():
        raise SystemExit('Программа остановлена: нет переменных окружения.')

    # Создаем сессию для бота
    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()
    timestamp = int(time.time())
    last_message = ''

    while True:
        try:
            response = get_api_answer(timestamp)
            homeworks = check_response(response)
            if homeworks:
                message = parse_status(homeworks[0])
                if send_message(vk, message):
                    timestamp = response.get('current_date', timestamp)
                    last_message = ''
            else:
                logger.debug('Новых статусов в ответе нет.')
        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logger.error(message)
            if message != last_message and send_message(vk, message):
                last_message = message
        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s, %(levelname)s, %(message)s, %(name)s',
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    main()
