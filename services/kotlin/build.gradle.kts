plugins {
    application
    kotlin("jvm") version "2.5.0"
}

repositories {
    mavenCentral()
}

kotlin {
    jvmToolchain(25)
}

dependencies {
    implementation("io.javalin:javalin:7.3.0")
    runtimeOnly("org.slf4j:slf4j-simple:2.0.20")
    testImplementation(platform("org.junit:junit-bom:6.1.3"))
    testImplementation("org.junit.jupiter:junit-jupiter")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

application {
    mainClass.set("benchmark.MainKt")
}

tasks.test {
    useJUnitPlatform()
}
