from aiogram.filters.callback_data import CallbackData


class MenuCB(CallbackData, prefix="menu"):
    action: str


class DeviceListCB(CallbackData, prefix="dlist"):
    page: int


class DeviceCB(CallbackData, prefix="dev"):
    action: str
    device_id: int


class EditFieldCB(CallbackData, prefix="editf"):
    device_id: int
    field: str


class EmployeePickCB(CallbackData, prefix="emppick"):
    mode: str
    employee_id: int
    device_id: int = 0


class StatusPickCB(CallbackData, prefix="statpick"):
    device_id: int
    status: str


class RepairCB(CallbackData, prefix="rep"):
    action: str
    repair_id: int
    device_id: int


class SessionCB(CallbackData, prefix="ses"):
    action: str
    session_id: int = 0


class SessionMarkCB(CallbackData, prefix="smark"):
    session_id: int
    device_id: int
