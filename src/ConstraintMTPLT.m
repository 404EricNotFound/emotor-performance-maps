function [c,ceq] = ConstraintMTPLT( ...
    x,...
    TorqueRequest,...
    OmegaElectrical,...
    VoltageLimit,...
    TorqueFcn,...
    PsiDFcn,...
    PsiQFcn,...
    Rs,...
    IPeakLimit)

IfRef = x(1);
IdRef = x(2);
IqRef = x(3);

Torque = TorqueFcn(IfRef,IdRef,IqRef);

PsiD = PsiDFcn(IfRef,IdRef,IqRef);
PsiQ = PsiQFcn(IfRef,IdRef,IqRef);

if ~all(isfinite([Torque PsiD PsiQ]))

    c = [1;1];
    ceq = 1;
    return

end

Vd = Rs*IdRef - OmegaElectrical*PsiQ;
Vq = Rs*IqRef + OmegaElectrical*PsiD;

VoltagePeak = hypot(Vd,Vq);
IPeak = hypot(IdRef,IqRef);

c = [VoltagePeak - VoltageLimit
     IPeak - IPeakLimit];

ceq = Torque - TorqueRequest;

end