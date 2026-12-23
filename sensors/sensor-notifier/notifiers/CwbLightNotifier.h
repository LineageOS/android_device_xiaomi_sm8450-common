/*
 * Copyright (C) 2026 The LineageOS Project
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#pragma once

#include <cstdint>
#include <memory>

#include "SensorNotifier.h"
#include "udals/CwbClient.h"
#include "udals/UDalsBleedCompensator.h"

// Compensates the light sensor for the screen content above it, captured using CWB, and reports the
// result to SSC. Passes on the factory sensor if there is no model.
class CwbLightNotifier : public SensorNotifier {
  public:
    explicit CwbLightNotifier(sp<ISensorManager> manager);
    ~CwbLightNotifier() override;

  protected:
    void notify() override;

  private:
    void updateBacklight(uint32_t rawBacklight);
    bool setSensorEnabled(bool enable);

    bool mEnabled = false;
    bool mForwardDisplayState = true;
    int32_t mSamplingPeriodUs = 20000;
    std::shared_ptr<UDalsBleedCompensator> mCompensator;
    std::shared_ptr<CwbClient> mCwbClient;
};
