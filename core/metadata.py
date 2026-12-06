import subprocess
import os
from core.realmeta import finalize_quicktime
from utils.helpers import (
    get_random_date_last_week, get_random_device, get_random_ios_version,
    get_random_aperture, get_random_focal_length, get_random_altitude,
    get_gps_for_city, format_gps_coordinates, build_lens_model
)


class MetadataManager:
    """Завершающая правка метаданных готового файла.

    settings — снимок настроек, processor — тот, что собирал команды
    (у него лежат моменты съёмки выходных файлов).
    """

    def __init__(self, settings, processor=None):
        self.app = settings
        self.processor = processor

    def apply_exiftool_postprocessing(self, output_path, log_callback=None):
        if not os.path.exists(output_path):
            return
        
        def log(text):
            if log_callback:
                log_callback(text)
        
        if self.app.real_metadata.get():
            # значения уже записаны ffmpeg в QuickTime Keys, exiftool не нужен:
            # он дописал бы лишние XMP и UserData, которых нет у настоящего iPhone
            try:
                utc = self.processor.meta_times.pop(output_path, None) if self.processor else None
                r = finalize_quicktime(output_path, utc)
                log("✅ Метаданные в структуре QuickTime"
                    + (", даты записаны" if r["dates"] else ", ⚠️ даты не записаны")
                    + (", бренд qt" if r["ftyp"] else ", ⚠️ заголовок ftyp не изменён")
                    + (", следы кодировщика удалены" if r["compressor"] or r["vendor"] else ""))
            except Exception as e:
                log(f"⚠️ Не удалось завершить метаданные: {e}")
            return

        try:
            exiftool_cmd = ["exiftool", "-overwrite_original", "-api", "QuickTimeUTC=1"]
            
            if self.app.random_time.get():
                random_date = get_random_date_last_week()
                date_str = random_date.strftime("%Y:%m:%d %H:%M:%S")
                exiftool_cmd += [
                    f"-CreateDate={date_str}",
                    f"-ModifyDate={date_str}",
                    f"-TrackCreateDate={date_str}",
                    f"-TrackModifyDate={date_str}",
                    f"-MediaCreateDate={date_str}",
                    f"-MediaModifyDate={date_str}",
                    f"-ContentCreateDate={date_str}",
                ]
            
            exiftool_cmd += [
                "-Encoder=",
                "-CompressorName=",
                "-EncodedBy=",
                "-WritingLibrary=",
                "-HandlerDescription=SoundHandler",
                "-HandlerType=Metadata Tags",
            ]
            
            if self.app.random_device.get():
                model = get_random_device()
                exiftool_cmd += ["-Make=Apple", f"-Model={model}"]
                
                if self.app.random_focal.get():
                    focal_35mm, real_focal = get_random_focal_length()
                else:
                    focal_35mm, real_focal = "26mm", 1.78
                
                aperture = get_random_aperture() if self.app.random_aperture.get() else 1.78
                lens_model = build_lens_model(model, real_focal, aperture)
                
                exiftool_cmd += [
                    f"-LensModel={lens_model}",
                    f"-FocalLengthIn35mmFormat={focal_35mm.replace('mm', '')}",
                ]
            
            if self.app.random_ios.get():
                exiftool_cmd += [f"-Software={get_random_ios_version()}"]
            
            if self.app.random_gps.get():
                # тот же город, что ffmpeg записал в этот файл (важно при «Случайном городе»)
                city = self.processor.meta_cities.pop(output_path, None) if self.processor else None
                city = city or self.app.selected_city.get()
                lat, lon = get_gps_for_city(city)
                altitude = get_random_altitude() if self.app.random_altitude.get() else 143.902
                gps_str = format_gps_coordinates(lat, lon, altitude)
                
                exiftool_cmd += [
                    f"-Location={gps_str}",
                    f"-GPSLatitude={lat}",
                    f"-GPSLongitude={lon}",
                    f"-GPSAltitude={altitude}",
                    "-GPSAltitudeRef=Above Sea Level",
                ]
            
            exiftool_cmd.append(output_path)
            
            result = subprocess.run(exiftool_cmd, capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0:
                log("✅ ExifTool pass 1 applied")
            else:
                log(f"⚠️ ExifTool pass 1 warning: {result.stderr.strip()}")
            
            cleanup_cmd = ["exiftool", "-overwrite_original", "-XMPToolkit=", output_path]
            result2 = subprocess.run(cleanup_cmd, capture_output=True, text=True, timeout=30)
            
            if result2.returncode == 0:
                log("✅ XMP Toolkit removed")
            
            backup = output_path + "_original"
            if os.path.exists(backup):
                try:
                    os.remove(backup)
                except OSError:
                    pass
        
        except FileNotFoundError:
            log("⚠️ ExifTool не найден. Установите: brew install exiftool")
        except Exception as e:
            log(f"⚠️ ExifTool error: {e}")