% Operating limits matching the continuous and peak torque CSV files.
ScriptDir = fileparts(mfilename('fullpath'));
RepositoryDir = fileparts(ScriptDir);
addpath(ScriptDir)

ContinuousIPeak = 190;
ContinuousIf = 6.4;
PeakIPeak = 500;
PeakIf = 10;

ContinuousData = ElectricMachinePerformance(...
    ContinuousIPeak,ContinuousIf,false,false,false);
PeakData = ElectricMachinePerformance(PeakIPeak,PeakIf,false,false,false);

speed_cont = ContinuousData.SpeedRPM;
t_cont = ContinuousData.TorqueNm;
speed_peak = PeakData.SpeedRPM;
t_peak = PeakData.TorqueNm;

% Mechanical power in kW: torque [Nm] * angular speed [rad/s].
p_cont = t_cont .* speed_cont .* (2*pi/60) ./ 1000;
p_peak = t_peak .* speed_peak .* (2*pi/60) ./ 1000;

figure('Color','w');
hold on;
grid on;
box on;

% Power axis.
yyaxis right
p6 = plot(speed_cont,p_cont,'-','LineWidth',2);
hold on
p7 = plot(speed_peak,p_peak,'--','LineWidth',2);
ylabel('Power [kW]','FontSize',12)

% Torque axis.
yyaxis left
p8 = plot(speed_cont,t_cont,'-','LineWidth',2);
p9 = plot(speed_peak,t_peak,'--','LineWidth',2);
ylabel('Torque [Nm]','FontSize',12)
ylim([0,900])

xlabel('Speed [rpm]','FontSize',12)
title('Motor Torque and Power vs Speed','FontSize',14)
xlim([min([speed_cont; speed_peak]), max([speed_cont; speed_peak])])

legend([p6 p7 p8 p9],...
    {'Continuous Power','Peak Power','Continuous Torque','Peak Torque'},...
    'Location','best')

set(gca,'FontSize',11,...
    'LineWidth',1,...
    'GridAlpha',0.2,...
    'MinorGridAlpha',0.1)
grid on
