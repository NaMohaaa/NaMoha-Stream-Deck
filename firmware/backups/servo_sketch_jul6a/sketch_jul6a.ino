#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

#define SDA_PIN 8
#define SCL_PIN 9

Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver(0x40);

#define SERVO_FREQ 50

// Safer pulse range for MG996R
#define SERVOMIN 150
#define SERVOMAX 470

// Servo channels on PCA9685
#define SERVO_0 0
#define SERVO_1 1
#define SERVO_2 2
#define SERVO_3 3

int currentAngle[4] = {90, 90, 90, 90};

int angleToPulse(int angle) {
  angle = constrain(angle, 30, 150);
  return map(angle, 0, 180, SERVOMIN, SERVOMAX);
}

void setServoAngle(int channel, int angle) {
  angle = constrain(angle, 30, 150);
  int pulse = angleToPulse(angle);
  pwm.setPWM(channel, 0, pulse);
}

void moveAllSmooth(int target0, int target1, int target2, int target3, int stepDelay) {
  int targetAngle[4] = {
    constrain(target0, 30, 150),
    constrain(target1, 30, 150),
    constrain(target2, 30, 150),
    constrain(target3, 30, 150)
  };

  bool moving = true;

  while (moving) {
    moving = false;

    for (int i = 0; i < 4; i++) {
      if (currentAngle[i] < targetAngle[i]) {
        currentAngle[i]++;
        moving = true;
      } 
      else if (currentAngle[i] > targetAngle[i]) {
        currentAngle[i]--;
        moving = true;
      }

      setServoAngle(i, currentAngle[i]);
    }

    delay(stepDelay);
  }
}

void centerAll() {
  moveAllSmooth(90, 90, 90, 90, 15);
}

void waveMotion() {
  for (int i = 0; i < 3; i++) {
    moveAllSmooth(60, 120, 60, 120, 10);
    delay(300);

    moveAllSmooth(120, 60, 120, 60, 10);
    delay(300);
  }
}

void taskSequence() {
  Serial.println("Centering...");
  centerAll();
  delay(1000);

  Serial.println("Pose A...");
  moveAllSmooth(60, 90, 120, 90, 15);
  delay(1000);

  Serial.println("Pose B...");
  moveAllSmooth(120, 120, 60, 60, 15);
  delay(1000);

  Serial.println("Wave motion...");
  waveMotion();

  Serial.println("Return center...");
  centerAll();
  delay(1500);
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  Wire.begin(SDA_PIN, SCL_PIN);

  pwm.begin();
  pwm.setPWMFreq(SERVO_FREQ);

  delay(500);

  Serial.println("Starting 4-servo task sequence...");

  for (int i = 0; i < 4; i++) {
    setServoAngle(i, 90);
  }

  delay(1500);
}

void loop() {
  taskSequence();
}
