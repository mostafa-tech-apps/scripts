ARG BUILD_IMAGE=maven:3-eclipse-temurin-25
FROM ${BUILD_IMAGE} AS build
WORKDIR /src
COPY pom.xml ./
COPY src ./src
RUN mvn -B -q package -DskipTests

FROM eclipse-temurin:25-jre
COPY --from=build /src/target/app.jar /app.jar
# With < 2 GB of memory the JVM would pick SerialGC, so ask for G1 explicitly.
CMD ["java", "-XX:+UseG1GC", "-XX:MaxRAMPercentage=70", "-jar", "/app.jar"]
