from aiogram.fsm.state import State, StatesGroup

# состояния регистрации пациента
class Registration(StatesGroup):
    full_name = State()
    phone = State()
    gender = State()

class ProfileEdit(StatesGroup):
    full_name = State()
    phone = State()
    gender = State()

# Состояния записи на приём
class Appointment(StatesGroup):
    service = State()
    doctor = State()
    date = State()
    time = State()
    confirmation = State()

