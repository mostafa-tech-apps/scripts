ARG BUILD_IMAGE=mcr.microsoft.com/dotnet/sdk:10.0
FROM ${BUILD_IMAGE} AS build
ENV DOTNET_CLI_TELEMETRY_OPTOUT=1
WORKDIR /src
COPY bench.csproj Program.cs ./
RUN dotnet publish -c Release -o /out

FROM mcr.microsoft.com/dotnet/aspnet:10.0
ENV ASPNETCORE_HTTP_PORTS=
COPY --from=build /out /app
CMD ["dotnet", "/app/bench.dll"]
