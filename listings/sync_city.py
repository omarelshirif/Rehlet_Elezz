# المدينة الوحيدة اللي بيتم سحب الإعلانات والطلبات منها في كل أوامر المزامنة.
TARGET_CITY_NAME = "الرياض"

# معرّف الرياض في DealApp (باراميتر city في /production/ad و /production/request).
DEALAPP_TARGET_CITY_ID = "6009d941950ada00061eeeab"


def is_target_city(city_name) -> bool:
    return (city_name or "").strip() == TARGET_CITY_NAME
