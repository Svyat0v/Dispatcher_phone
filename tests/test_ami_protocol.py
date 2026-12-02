from app.telephony.ami_protocol import parse_ami_frames

print("Начинаем проверку AMI...")

data = (
    b"Event: Newchannel\r\n"
    b"Channel: PJSIP/rostelecom-00000001\r\n"
    b"CallerIDNum: 89001234567\r\n"
    b"Uniqueid: 123456.1\r\n"
    b"\r\n"
)

messages, remaining = parse_ami_frames(data)

assert len(messages) == 1
assert remaining == b""

event = messages[0]

assert event["Event"] == "Newchannel"
assert event["CallerIDNum"] == "89001234567"

print("Тип события:", event["Event"])
print("Номер телефона:", event["CallerIDNum"])
print("ID канала:", event["Uniqueid"])
print("Тест AMI успешно пройден!")