from aiogram.fsm.state import State, StatesGroup


class RegisterDeviceForm(StatesGroup):
    name = State()
    model = State()
    serial_number = State()
    location = State()
    responsible_employee = State()


class EditDeviceForm(StatesGroup):
    waiting_location = State()
    waiting_text_value = State()


class SearchDeviceForm(StatesGroup):
    waiting_query = State()


class AddPhotoForm(StatesGroup):
    waiting_photo = State()


class AddRepairForm(StatesGroup):
    waiting_description = State()
    waiting_cost = State()


class InventorySessionForm(StatesGroup):
    waiting_title = State()
