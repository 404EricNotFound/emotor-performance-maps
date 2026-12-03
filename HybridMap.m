clear
close all
clc

%% Parameters

V_DC = 750;          % [V]
Rs   = 40.9e-3;      % [Ohm]
Rf   = 11.48;        % [Ohm]

pp   = 4;            % pole pairs
nrpm = 2500;         % mechanical speed [rpm]

omega_m = 2*pi*nrpm/60;
omega_e = pp*omega_m;

Vmax = V_DC/sqrt(3);

%% Flux Map

Flux = readtable('FluxMap.csv');

Flux = groupsummary(Flux,...
    {'DCFieldCurrent','IPeak','PhaseAdvance'},...
    'mean',...
    {'PsiD','PsiQ'});

Flux.Id = -Flux.IPeak .* sind(Flux.PhaseAdvance);
Flux.Iq =  Flux.IPeak .* cosd(Flux.PhaseAdvance);

%% Torque Map

Torque = readtable('TorqueMap.csv');

Torque.Id = -Torque.IPeak .* sind(Torque.PhaseAdvance);
Torque.Iq =  Torque.IPeak .* cosd(Torque.PhaseAdvance);

Torque.AvgTorque = Torque.AvgTorque/1000;

%% Core Loss Map

Core = readtable('CoreLossMap.csv');

Core.Id = -Core.IPeak .* sind(Core.PhaseAdvance);
Core.Iq =  Core.IPeak .* cosd(Core.PhaseAdvance);

%% Merge Maps

Map = innerjoin( ...
    Torque(:,{'DCFieldCurrent','IPeak','PhaseAdvance',...
              'Id','Iq','AvgTorque'}), ...
    Flux(:,{'DCFieldCurrent','IPeak','PhaseAdvance',...
            'mean_PsiD','mean_PsiQ'}), ...
    'Keys',{'DCFieldCurrent','IPeak','PhaseAdvance'});

Map = innerjoin( ...
    Map,...
    Core(:,{'DCFieldCurrent','IPeak','PhaseAdvance',...
            'AvgCoreLoss'}),...
    'Keys',{'DCFieldCurrent','IPeak','PhaseAdvance'});

%% Remove invalid rows

idx = isfinite(Map.AvgTorque) & ...
      isfinite(Map.mean_PsiD) & ...
      isfinite(Map.mean_PsiQ) & ...
      isfinite(Map.AvgCoreLoss);

Map = Map(idx,:);

%% Interpolants

F_T = scatteredInterpolant( ...
    Map.DCFieldCurrent,...
    Map.Id,...
    Map.Iq,...
    Map.AvgTorque,...
    'natural','none');

F_Core = scatteredInterpolant( ...
    Map.DCFieldCurrent,...
    Map.Id,...
    Map.Iq,...
    Map.AvgCoreLoss,...
    'natural','none');

F_Psid = scatteredInterpolant( ...
    Map.DCFieldCurrent,...
    Map.Id,...
    Map.Iq,...
    Map.mean_PsiD,...
    'natural','none');

F_Psiq = scatteredInterpolant( ...
    Map.DCFieldCurrent,...
    Map.Id,...
    Map.Iq,...
    Map.mean_PsiQ,...
    'natural','none');

%% Bounds from dataset

If_min = min(Map.DCFieldCurrent);
If_max = max(Map.DCFieldCurrent);

Id_min = min(Map.Id);
Id_max = max(Map.Id);

Iq_min = min(Map.Iq);
Iq_max = max(Map.Iq);

lb = [If_min Id_min Iq_min];
ub = [If_max Id_max Iq_max];

%% Torque vector

Tmax = floor(max(Map.AvgTorque));

TorqueVector = 0:5:Tmax;

%% Optimizer

opts = optimoptions('fmincon',...
    'Algorithm','sqp',...
    'Display','none',...
    'MaxIterations',500,...
    'ConstraintTolerance',1e-3,...
    'OptimalityTolerance',1e-6);

%% Results

MTPLT = nan(length(TorqueVector),12);

%% Initial guess

[~,idx0] = min(abs(Map.AvgTorque));

x0 = [ ...
    Map.DCFieldCurrent(idx0) ...
    Map.Id(idx0) ...
    Map.Iq(idx0)];

%% Sweep torque

for k = 1:length(TorqueVector)

    Treq = TorqueVector(k);

    idxCandidates = abs(Map.AvgTorque-Treq) <= 2;

    if any(idxCandidates)

        CandidatePoints = [ ...
            Map.DCFieldCurrent(idxCandidates) ...
            Map.Id(idxCandidates) ...
            Map.Iq(idxCandidates)];

        PtotCandidates = ...
            1.5*Rs*(CandidatePoints(:,2).^2 + CandidatePoints(:,3).^2)+...
            Rf*(CandidatePoints(:,1).^2)+...
            Map.AvgCoreLoss(idxCandidates);

        [~,imin] = min(PtotCandidates);

        x0 = CandidatePoints(imin,:);

    end

    CostFun = @(x) ...
        1.5*Rs*(x(2)^2+x(3)^2)+...
        Rf*x(1)^2+...
        F_Core(x(1),x(2),x(3));

    NonLinear = @(x) localConstraints( ...
        x,...
        Treq,...
        F_T,...
        F_Psid,...
        F_Psiq,...
        Rs,...
        omega_e,...
        Vmax);

    try

        [xopt,Pmin,exitflag] = fmincon( ...
            CostFun,...
            x0,...
            [],[],[],[],...
            lb,ub,...
            NonLinear,...
            opts);

        if exitflag <= 0
            continue
        end

        If = xopt(1);
        Id = xopt(2);
        Iq = xopt(3);

        TorqueOpt = F_T(If,Id,Iq);

        Psid = F_Psid(If,Id,Iq);
        Psiq = F_Psiq(If,Id,Iq);

        CoreLoss = F_Core(If,Id,Iq);

        Vd = Rs*Id - omega_e*Psiq;
        Vq = Rs*Iq + omega_e*Psid;

        Vpk = hypot(Vd,Vq);

        PcuS = 1.5*Rs*(Id^2 + Iq^2);
        PcuF = Rf*If^2;

        MTPLT(k,:) = [ ...
            Treq ...
            TorqueOpt ...
            If ...
            Id ...
            Iq ...
            Psid ...
            Psiq ...
            PcuS ...
            PcuF ...
            CoreLoss ...
            Pmin ...
            Vpk];

        x0 = xopt;

    catch

    end

end

%% Remove empty rows

MTPLT(any(isnan(MTPLT),2),:) = [];

%% Result table

MTPLT = array2table(MTPLT,...
    'VariableNames',{...
    'TorqueRequest',...
    'Torque',...
    'If',...
    'Id',...
    'Iq',...
    'PsiD',...
    'PsiQ',...
    'PcuStator',...
    'PcuField',...
    'PCore',...
    'PTotal',...
    'Vpk'});

%% Save

writetable(MTPLT,'MTPLT.csv');

%% Plots

figure

subplot(2,2,1)
plot(MTPLT.Torque,MTPLT.Id,'LineWidth',2)
hold on
plot(MTPLT.Torque,MTPLT.Iq,'LineWidth',2)
grid on
xlabel('Torque [Nm]')
ylabel('Current [A]')
legend('Id','Iq','Location','best')

subplot(2,2,2)
plot(MTPLT.Torque,MTPLT.If,'LineWidth',2)
grid on
xlabel('Torque [Nm]')
ylabel('Field Current [A]')

subplot(2,2,3)
plot(MTPLT.Torque,MTPLT.PTotal,'LineWidth',2)
grid on
xlabel('Torque [Nm]')
ylabel('Total Losses [W]')

subplot(2,2,4)
plot(MTPLT.Torque,MTPLT.Vpk,'LineWidth',2)
hold on
yline(Vmax,'r--')
grid on
xlabel('Torque [Nm]')
ylabel('Voltage Peak [V]')

%% Local Function

function [c,ceq] = localConstraints( ...
    x,...
    Treq,...
    F_T,...
    F_Psid,...
    F_Psiq,...
    Rs,...
    omega_e,...
    Vmax)

If = x(1);
Id = x(2);
Iq = x(3);

T = F_T(If,Id,Iq);

Psid = F_Psid(If,Id,Iq);
Psiq = F_Psiq(If,Id,Iq);

if any(isnan([T Psid Psiq]))

    c = 1;
    ceq = 0;
    return

end

Vd = Rs*Id - omega_e*Psiq;
Vq = Rs*Iq + omega_e*Psid;

Vpk = hypot(Vd,Vq);

c = Vpk - Vmax;

ceq = T - Treq;

end