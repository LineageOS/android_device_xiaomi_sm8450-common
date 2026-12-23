/*
 * Copyright (C) 2024 The LineageOS Project
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#pragma once

#include <cstdint>
#include <mutex>
#include <optional>

enum notify_t {
    BRIGHTNESS = 17,
    DC_STATE = 18,
    DISPLAY_FREQUENCY = 20,
    REPORT_VALUE = 201,
    POWER_STATE = 202,
};

enum command_t {
    CALIBRATE = 1,
    SET_CONFIG = 2,
    GET_CONFIG = 3,
    SELFTEST = 4,
    SEND_NOTIFY = 5,
    GET_CALIBRATED = 6,
    SET_DEBUG = 7,
};

struct _oem_msg {
    uint32_t sensorType;
    // Set by stock, but not read by libssccalapi
    notify_t notifyTypeInt;
    // Contains the result after the call
    float valueCount;
    float command;
    float notifyType;
    float value;
    float cct;
    float unused[59];
};

// process_msg() clears this many bytes
static_assert(sizeof(_oem_msg) == 264);

typedef void (*init_current_sensors_t)(bool debug);
typedef int (*process_msg_t)(_oem_msg* msg);

class SscCalApiWrapper {
  public:
    static SscCalApiWrapper& getInstance();

    void initCurrentSensors(bool debug);
    int sendNotify(uint32_t sensorType, notify_t notifyType, float value,
                   std::optional<float> cct = std::nullopt);

  private:
    SscCalApiWrapper();
    ~SscCalApiWrapper();

    std::mutex mMutex;
    void* mSscCalApiHandle = nullptr;
    process_msg_t process_msg = nullptr;
    init_current_sensors_t init_current_sensors = nullptr;
};
