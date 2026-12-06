CITIES_GPS = {
    "New York, USA": (40.7128, -74.0060),
    "Los Angeles, USA": (34.0522, -118.2437),
    "Miami, USA": (25.7617, -80.1918),
    "London, UK": (51.5074, -0.1278),
    "Paris, France": (48.8566, 2.3522),
    "Berlin, Germany": (52.5200, 13.4050),
    "Tokyo, Japan": (35.6762, 139.6503),
    "Dubai, UAE": (25.2048, 55.2708),
    "Singapore": (1.3521, 103.8198),
    "Sydney, Australia": (-33.8688, 151.2093),
    "Moscow, Russia": (55.7558, 37.6173),
    "Istanbul, Turkey": (41.0082, 28.9784),
}

APPLE_DEVICES = [
    "iPhone 11 Pro", "iPhone 11 Pro Max",
    "iPhone 12", "iPhone 12 Pro", "iPhone 12 Pro Max",
    "iPhone 13", "iPhone 13 Pro", "iPhone 13 Pro Max",
    "iPhone 14", "iPhone 14 Pro", "iPhone 14 Pro Max",
    "iPhone 15", "iPhone 15 Pro", "iPhone 15 Pro Max",
    "iPhone 16", "iPhone 16 Pro", "iPhone 16 Pro Max",
    "iPhone 17 Air", "iPhone 17e", "iPhone 17 Pro", "iPhone 17 Pro Max",
    "iPhone 18 Pro", "iPhone 18 Pro Max",
    "iPad Pro 11", "iPad Pro 12.9", "iPad Air",
]

IOS_VERSIONS = [
    "17.5.1", "17.6.1", "17.7.1",
    "18.0.1", "18.1.1", "18.2.1", "18.3.1", "18.4.1",
    "26.0.1", "26.1.1", "26.2.1", "26.3.1", "26.4.1", "26.5.1",
]

CAMERA_SPECS = {
    "24mm": (1.5, 2.0),
    "26mm": (1.6, 2.1),
    "28mm": (1.7, 2.2),
    "35mm": (2.2, 2.8),
    "52mm": (3.3, 4.2),
    "77mm": (4.8, 6.0),
}

# Часовой пояс города: смещение в метаданных должно совпадать с GPS
CITY_TZ = {
    "New York, USA": "America/New_York",
    "Los Angeles, USA": "America/Los_Angeles",
    "Miami, USA": "America/New_York",
    "London, UK": "Europe/London",
    "Paris, France": "Europe/Paris",
    "Berlin, Germany": "Europe/Berlin",
    "Tokyo, Japan": "Asia/Tokyo",
    "Dubai, UAE": "Asia/Dubai",
    "Singapore": "Asia/Singapore",
    "Sydney, Australia": "Australia/Sydney",
    "Moscow, Russia": "Europe/Moscow",
    "Istanbul, Turkey": "Europe/Istanbul",
}

# Минимальная мажорная версия iOS, с которой выпускалось поколение iPhone
IOS_MIN_MAJOR = {"11": 13, "12": 14, "13": 15, "14": 16, "15": 17, "16": 18, "17": 26, "18": 26}

# Типичная высота города над уровнем моря, м
CITY_ELEVATION = {
    "New York, USA": 10, "Los Angeles, USA": 90, "Miami, USA": 2, "London, UK": 25,
    "Paris, France": 35, "Berlin, Germany": 35, "Tokyo, Japan": 40, "Dubai, UAE": 10,
    "Singapore": 15, "Sydney, Australia": 40, "Moscow, Russia": 150, "Istanbul, Turkey": 60,
}

# Камеры iPhone по поколениям: (вес, эквивалент 35 мм, реальное фокусное, мм, диафрагма).
# Значения типичные, чтобы связка «модель, фокус, диафрагма» не противоречила сама себе.
LENS_TABLE = {
    "11": {"base": [(70, 26, 4.25, 1.8), (30, 13, 1.54, 2.4)],
           "pro": [(55, 26, 4.25, 1.8), (20, 13, 1.54, 2.4), (25, 52, 6.0, 2.0)]},
    "12": {"base": [(75, 26, 4.2, 1.6), (25, 13, 1.54, 2.4)],
           "pro": [(55, 26, 4.2, 1.6), (20, 13, 1.54, 2.4), (25, 52, 6.0, 2.0)],
           "promax": [(55, 26, 5.1, 1.6), (20, 13, 1.54, 2.4), (25, 65, 7.0, 2.2)]},
    "13": {"base": [(75, 26, 5.1, 1.6), (25, 13, 1.57, 2.4)],
           "pro": [(55, 26, 5.7, 1.5), (20, 13, 1.57, 1.8), (25, 77, 9.0, 2.8)]},
    "14": {"base": [(75, 26, 5.7, 1.5), (25, 13, 1.54, 2.4)],
           "pro": [(55, 24, 6.86, 1.78), (20, 13, 2.22, 2.2), (25, 77, 9.0, 2.8)]},
    "15": {"base": [(75, 26, 5.96, 1.6), (25, 13, 2.22, 2.4)],
           "pro": [(55, 24, 6.765, 1.78), (20, 13, 2.22, 2.2), (25, 77, 9.0, 2.8)],
           "promax": [(70, 24, 6.765, 1.78), (30, 13, 2.22, 2.2)]},
    "16": {"base": [(75, 26, 5.96, 1.6), (25, 13, 2.22, 2.2)],
           "pro": [(70, 24, 6.765, 1.78), (30, 13, 2.22, 2.2)]},
    "ipad": {"base": [(70, 26, 4.25, 1.8), (30, 13, 1.54, 2.4)]},
}
LENS_TABLE["17"] = LENS_TABLE["18"] = LENS_TABLE["16"]

VIDEO_EXTENSIONS = ('.mp4', '.mov', '.mkv', '.avi', '.webm')
PHOTO_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff')

# Restrained desktop palette. Flat surfaces keep resize and scrolling inexpensive.
COLORS = {
    'bg_base': '#F3F4F1',
    'sidebar': '#E8EBE6',
    'surface': '#FFFFFF',
    'border': '#D7DDD6',
    'input_bg': '#F7F8F5',
    'input_border': '#939F99',
    'btn_fill': '#FFFFFF',
    'btn_hover': '#E4EAF4',
    'btn_border': '#9CA7A1',
    'accent': '#2855D9',
    'accent_hover': '#1941B5',
    'on_accent': '#FFFFFF',
    'active_fill': '#E0E8FF',
    'check_border': '#7E8C84',
    'scroll_thumb': '#829087',
    'text_primary': '#202B25',
    'text_secondary': '#526057',
    'text_hint': '#526057',
    'text_muted': '#657169',
    'success': '#217044',
    'error': '#B62C3C',
    'warning': '#87541B',
}
