// Open-drain device-to-host PS/2 stimulus, controlled over USB serial.
#if !defined(ARDUINO_SAMD_NANO_33_IOT)
#error "Select Arduino Nano 33 IoT with the Arduino SAMD Boards core"
#endif

constexpr uint8_t dataPin = 4;
constexpr uint8_t clockPin = 5;
constexpr unsigned int halfClockUs = 35;
char request[48];
size_t used = 0;
bool tooLong = false;

void drive(uint8_t pin, bool release) {
    if (release) {
        pinMode(pin, INPUT);
    } else {
        digitalWrite(pin, LOW);
        pinMode(pin, OUTPUT);
    }
}

void sendBit(bool bit) {
    // CLK is released here. Change DATA 20 us before the next falling edge.
    delayMicroseconds(15);
    drive(dataPin, bit);
    delayMicroseconds(halfClockUs - 15);
    drive(clockPin, false);
    delayMicroseconds(halfClockUs);
    drive(clockPin, true);
}

void sendFrame(uint8_t value, char fault) {
    bool parity = true;
    sendBit(fault == 'S');
    for (uint8_t i = 0; i < 8; ++i) {
        const bool bit = (value >> i) & 1;
        parity ^= bit;
        sendBit(bit);
    }
    sendBit(parity ^ (fault == 'P'));
    sendBit(fault != 'T');
    delayMicroseconds(halfClockUs);
    drive(dataPin, true);
    delayMicroseconds(halfClockUs);
}

void handleRequest() {
    if (strcmp(request, "PING") == 0) {
        Serial.println("PIO_PS2_NANO_V1");
        return;
    }
    unsigned int sequence, value;
    char fault, extra;
    if (sscanf(request, "SEND %u %u %c %c", &sequence, &value, &fault, &extra) != 3 ||
        sequence > 65535 || value > 255 || strchr("VPTS", fault) == nullptr) {
        Serial.println("ERROR use PING or SEND sequence byte V|P|T|S");
        return;
    }
    sendFrame(value, fault);
    Serial.print("SENT ");
    Serial.print(sequence);
    Serial.print(' ');
    Serial.print(value);
    Serial.print(' ');
    Serial.println(fault);
}

void setup() {
    drive(clockPin, true);
    drive(dataPin, true);
    Serial.begin(115200);
}

void loop() {
    while (Serial.available()) {
        const char ch = Serial.read();
        if (ch == '\n') {
            if (tooLong) {
                Serial.println("ERROR request too long");
            } else {
                request[used] = '\0';
                handleRequest();
            }
            used = 0;
            tooLong = false;
        } else if (ch != '\r') {
            if (used < sizeof(request) - 1) {
                request[used++] = ch;
            } else {
                tooLong = true;
            }
        }
    }
}
