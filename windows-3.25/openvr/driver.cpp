// Experimental Windows extended-desktop OpenVR HMD. Registration is manual.
#include "openvr_driver.h"
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <fstream>
#include <string>
#include <chrono>
#include <initializer_list>

static std::string data_path() {
    const char *base = std::getenv("LOCALAPPDATA");
    return base ? std::string(base)+"/LarpTrinus" : "";
}
static std::string config_path() { return data_path()+"/openvr.conf"; }

class Hmd final : public vr::ITrackedDeviceServerDriver, public vr::IVRDisplayComponent {
    uint32_t index = vr::k_unTrackedDeviceIndexInvalid;
    int x = 0, y = 0;
    unsigned w = 1920, h = 1080;
    float ipd = .064f;
public:
    void configure() {
        std::ifstream f(config_path());
        int nx, ny; unsigned nw, nh; float ni;
        if (f >> nx >> ny >> nw >> nh >> ni && nx >= -32768 && ny >= -32768 &&
            nw >= 640 && nw <= 8192 && nw % 2 == 0 && nh >= 360 && nh <= 4320 &&
            ni >= .05f && ni <= .08f) { x=nx; y=ny; w=nw; h=nh; ipd=ni; }
    }
    vr::EVRInitError Activate(uint32_t id) override {
        index=id;
        auto c=vr::VRProperties()->TrackedDeviceToPropertyContainer(id);
        auto p=vr::VRProperties();
        p->SetStringProperty(c, vr::Prop_TrackingSystemName_String, "larptrinus");
        p->SetStringProperty(c, vr::Prop_ModelNumber_String, "Larp Trinus Extended");
        p->SetStringProperty(c, vr::Prop_SerialNumber_String, "LARP-HMD-001");
        p->SetStringProperty(c, vr::Prop_ManufacturerName_String, "Larp Trinus");
        p->SetStringProperty(c, vr::Prop_RenderModelName_String, "generic_hmd");
        p->SetBoolProperty(c, vr::Prop_IsOnDesktop_Bool, true);
        p->SetBoolProperty(c, vr::Prop_DisplayDebugMode_Bool, true);
        p->SetBoolProperty(c, vr::Prop_DeviceIsWireless_Bool, true);
        p->SetFloatProperty(c, vr::Prop_DisplayFrequency_Float, 60.f);
        p->SetFloatProperty(c, vr::Prop_SecondsFromVsyncToPhotons_Float, .03f);
        p->SetFloatProperty(c, vr::Prop_UserIpdMeters_Float, ipd);
        return vr::VRInitError_None;
    }
    void Deactivate() override { index=vr::k_unTrackedDeviceIndexInvalid; }
    void EnterStandby() override {}
    void *GetComponent(const char *name) override {
        return !std::strcmp(name, vr::IVRDisplayComponent_Version) ?
            static_cast<vr::IVRDisplayComponent*>(this) : nullptr;
    }
    void DebugRequest(const char *, char *out, uint32_t n) override { if(n) out[0]=0; }
    vr::DriverPose_t GetPose() override { return pose(); }
    vr::DriverPose_t pose() const {
        vr::DriverPose_t p{};
        p.qWorldFromDriverRotation.w=1;
        p.qDriverFromHeadRotation.w=1;
        p.qRotation.w=1;
        p.deviceIsConnected=true;
        p.result=vr::TrackingResult_Running_OutOfRange;
        if (data_path().empty()) return p;
        std::ifstream f(data_path()+"/hmd.txt");
        long long stamp; int valid;
        double a,b,c,qw,qx,qy,qz;
        if (!(f >> stamp >> valid >> a >> b >> c >> qw >> qx >> qy >> qz) || valid!=1) return p;
        long long now=std::chrono::duration_cast<std::chrono::nanoseconds>(
            std::chrono::system_clock::now().time_since_epoch()).count();
        double norm=qw*qw+qx*qx+qy*qy+qz*qz;
        if (stamp>now || now-stamp>500000000LL || !std::isfinite(norm) ||
            std::abs(norm-1)>0.05 || !std::isfinite(a+b+c) ||
            std::abs(a)>10000 || std::abs(b)>10000 || std::abs(c)>10000) return p;
        p.vecPosition[0]=a; p.vecPosition[1]=b; p.vecPosition[2]=c;
        p.qRotation={qw,qx,qy,qz};
        p.poseTimeOffset=-(now-stamp)/1e9;
        p.poseIsValid=true;
        p.result=vr::TrackingResult_Running_OK;
        p.willDriftInYaw=true;
        return p;
    }
    void update() {
        if(index!=vr::k_unTrackedDeviceIndexInvalid)
            vr::VRServerDriverHost()->TrackedDevicePoseUpdated(index,pose(),sizeof(vr::DriverPose_t));
    }
    void GetWindowBounds(int32_t *a,int32_t *b,uint32_t *c,uint32_t *d) override {
        *a=x; *b=y; *c=w; *d=h;
    }
    bool IsDisplayOnDesktop() override { return true; }
    bool IsDisplayRealDisplay() override { return true; }
    void GetRecommendedRenderTargetSize(uint32_t *a,uint32_t *b) override { *a=w/2; *b=h; }
    void GetEyeOutputViewport(vr::EVREye e,uint32_t *a,uint32_t *b,uint32_t *c,uint32_t *d) override {
        *a=e==vr::Eye_Left?0:w/2; *b=0; *c=w/2; *d=h;
    }
    void GetProjectionRaw(vr::EVREye,float *l,float *r,float *t,float *b) override {
        *l=-1; *r=1; *t=-1; *b=1;
    }
    vr::DistortionCoordinates_t ComputeDistortion(vr::EVREye,float u,float v) override {
        vr::DistortionCoordinates_t d{};
        for (auto *p : {d.rfRed,d.rfGreen,d.rfBlue}) { p[0]=u; p[1]=v; }
        return d;
    }
    bool ComputeInverseDistortion(vr::HmdVector2_t *out,vr::EVREye,uint32_t,float u,float v) override {
        out->v[0]=u; out->v[1]=v; return true;
    }
};


class Provider final : public vr::IServerTrackedDeviceProvider {
    Hmd hmd;
public:
    vr::EVRInitError Init(vr::IVRDriverContext *context) override {
        VR_INIT_SERVER_DRIVER_CONTEXT(context);
        hmd.configure();
        vr::VRServerDriverHost()->TrackedDeviceAdded("LARP-HMD-001",vr::TrackedDeviceClass_HMD,&hmd);
        return vr::VRInitError_None;
    }
    void Cleanup() override { VR_CLEANUP_SERVER_DRIVER_CONTEXT(); }
    const char * const *GetInterfaceVersions() override { return vr::k_InterfaceVersions; }
    void RunFrame() override { hmd.update(); }
    bool ShouldBlockStandbyMode() override { return false; }
    void EnterStandby() override {}
    void LeaveStandby() override {}
};
static Provider provider;
VR_INTERFACE void *HmdDriverFactory(const char *name, int *error) {
    if (!std::strcmp(name,vr::IServerTrackedDeviceProvider_Version)) return &provider;
    if (error) *error=vr::VRInitError_Init_InterfaceNotFound;
    return nullptr;
}
