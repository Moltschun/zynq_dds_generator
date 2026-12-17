import math
# Параметры
 
ACC_WIDTH = 32
PHASE_WIDTH = 12
DATA_WIDTH = 14
LUT_DEPTH = 4096
MIDSCALE = 8192 
AMPLITUDE = 8191

def ftw_from_freq(f_out_hz: float, f_clk_hz: float = 10_000_000) -> int:
    if f_clk_hz <= 0:
        raise ValueError("Частота тактирования должна быть больше 0")

    max_ftw = 1 << ACC_WIDTH 

    ftw = math.floor((f_out_hz * max_ftw) / f_clk_hz + 0.5)

    if not (0 <= ftw < max_ftw):
        raise ValueError(f"FTW ({ftw}) выходит за пределы [0, {max_ftw - 1}]")

    return ftw

def build_sine_lut(amplitude=AMPLITUDE) -> list[int]:
    A_n = (8192 + A * sin(2 * math.pi * ))
    
    return
    
if __name__ == "__main__":

    ftw_1k = ftw_from_freq(1_000)
    print(f"1 кГц:   0x{ftw_1k:08X} ({ftw_1k})")
    assert ftw_1k == 0x00068DB9 == 429497

    ftw_100k = ftw_from_freq(100_000)
    print(f"100 кГц:   0x{ftw_100k:08X} ({ftw_100k})")
    assert ftw_100k == 0x028F5C29 == 42949673

    try:
        ftw_from_freq(10_000_000)
    except ValueError as e:
        print(f"Тест переполнения пройден: {e}")

    print("Все тесты успешно пройдены!")

