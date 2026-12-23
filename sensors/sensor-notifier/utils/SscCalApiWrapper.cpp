/*
 * Copyright (C) 2024 The LineageOS Project
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#define LOG_TAG "SscCalApiWrapper"

#include "SscCalApi.h"

#include <android-base/logging.h>
#include <dlfcn.h>

SscCalApiWrapper::SscCalApiWrapper() {
    mSscCalApiHandle = dlopen("libssccalapi@2.0.so", RTLD_NOW);
    if (mSscCalApiHandle != nullptr) {
        init_current_sensors =
                (init_current_sensors_t)dlsym(mSscCalApiHandle, "_Z20init_current_sensorsb");
        if (init_current_sensors == nullptr) {
            LOG(ERROR) << "could not find init_current_sensors: " << dlerror();
        }

        process_msg = (process_msg_t)dlsym(mSscCalApiHandle, "_Z11process_msgP8_oem_msg");
        if (process_msg == nullptr) {
            LOG(ERROR) << "could not find process_msg: " << dlerror();
        }
    } else {
        LOG(INFO) << "could not dlopen libssccalapi@2.0.so: " << dlerror();
    }
}

SscCalApiWrapper::~SscCalApiWrapper() {
    std::lock_guard<std::mutex> lock(mMutex);
    init_current_sensors = nullptr;
    process_msg = nullptr;
    if (mSscCalApiHandle != nullptr) {
        dlclose(mSscCalApiHandle);
        mSscCalApiHandle = nullptr;
    }
}

SscCalApiWrapper& SscCalApiWrapper::getInstance() {
    static SscCalApiWrapper instance;
    return instance;
}

void SscCalApiWrapper::initCurrentSensors(bool debug) {
    std::lock_guard<std::mutex> lock(mMutex);
    if (init_current_sensors != nullptr) {
        init_current_sensors(debug);
    }
}

int SscCalApiWrapper::sendNotify(uint32_t sensorType, notify_t notifyType, float value,
                                 std::optional<float> cct) {
    std::lock_guard<std::mutex> lock(mMutex);
    if (process_msg == nullptr) {
        return -1;
    }
    LOG(DEBUG) << "sending oem_msg for sensor " << sensorType << " with type: " << notifyType
               << " and value: " << value;
    _oem_msg msg = {
            .sensorType = sensorType,
            .notifyTypeInt = notifyType,
            .valueCount = cct ? 2.0f : 1.0f,
            .command = SEND_NOTIFY,
            .notifyType = static_cast<float>(notifyType),
            .value = value,
            .cct = cct.value_or(0.0f),
    };
    return process_msg(&msg);
}
