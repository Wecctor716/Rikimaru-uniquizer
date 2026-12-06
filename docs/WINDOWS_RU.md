# Запуск Rikimaru на Windows

## 1. Установите Python

Скачайте Python 3.10 или новее:

<https://www.python.org/downloads/windows/>

При установке обязательно включите пункт **Add Python to PATH**.

## 2. Установите FFmpeg

Откройте PowerShell и выполните:

```powershell
winget install Gyan.FFmpeg.Shared
```

Проверьте установку:

```powershell
ffmpeg -version
ffprobe -version
```

## 3. Скачайте проект

В PowerShell выполните:

```powershell
git clone https://github.com/Wecctor716/Rikimaru-uniquizer.git
cd Rikimaru-uniquizer
```

Если Git не установлен, скачайте проект через GitHub: **Code → Download ZIP**. Затем распакуйте архив и откройте PowerShell в распакованной папке.

## 4. Создайте окружение и установите зависимости

В папке проекта выполните:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 5. Запустите программу

```powershell
.venv\Scripts\python.exe main.py
```

В интерфейсе можно выбрать язык **Русский** или **English**. Выбор сохраняется автоматически.

ExifTool нужен только для старого режима метаданных. Для обычной работы достаточно Python, FFmpeg и зависимостей из `requirements.txt`.
