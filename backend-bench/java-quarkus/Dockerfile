ARG BUILD_IMAGE=maven:3-eclipse-temurin-25
FROM ${BUILD_IMAGE} AS build
WORKDIR /src
COPY pom.xml ./
COPY src ./src
RUN mvn -B -q package -DskipTests

FROM eclipse-temurin:25-jre
COPY --from=build /src/target/quarkus-app /app
# Same JVM flags as the Spring Boot image.
CMD ["java", "-XX:+UseG1GC", "-XX:MaxRAMPercentage=70", "-jar", "/app/quarkus-run.jar"]
